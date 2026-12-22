"""The weekly runner, without a database or network: subprocess.run is replaced."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_gameweek as runner

PASSWORD = "s3cret-Pa55word"
USER = "fake_user_x"
URL = f"postgresql+psycopg2://{USER}:{PASSWORD}@localhost:5432/fpl_test"


def write_profile(directory, host="127.0.0.1", port=5432, dbname="fpl_test"):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "profiles.yml").write_text(
        "fpl_gaffer:\n  target: dev\n  outputs:\n    dev:\n      type: postgres\n"
        f"      host: \"{host}\"\n      port: \"{port}\"\n      dbname: \"{dbname}\"\n"
        f"      user: {USER}\n      password: {PASSWORD}\n"
    )
    return directory


@pytest.fixture
def repo(tmp_path, monkeypatch):
    (tmp_path / "02-dbt").mkdir()
    (tmp_path / "02-dbt" / "dbt_project.yml").write_text("profile: 'fpl_gaffer'\n")
    write_profile(tmp_path / "profiles")
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setenv("database_url", URL)
    for name in ("PGHOST", "PGPORT", "DBT_PROFILES_DIR", "DBT_TARGET"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


class Calls(list):
    fail = None     # a word of the command that should fail
    code = 3
    stderr = ""

    def __call__(self, command, **options):
        self.append((command, options))
        if "--raw-dir" in command:
            raw = Path(command[command.index("--raw-dir") + 1])
            raw.mkdir(parents=True)
            for name in runner.PAYLOAD_FILES:
                (raw / name).write_text("{}")
        failed = self.fail is not None and self.fail in command
        return subprocess.CompletedProcess(command, self.code if failed else 0, stderr=self.stderr if failed else "")


@pytest.fixture
def calls(monkeypatch):
    recorded = Calls()
    monkeypatch.setattr(runner.subprocess, "run", recorded)
    return recorded


def labels(calls):
    out = []
    for command, _ in calls:
        if command[0] != sys.executable:
            out.append(command[0])
        elif command[1] == "-m":
            out.append(f"dbt {command[3]}")
        else:
            out.append(command[1])
    return out


def args(repo, *extra):
    return ["--profiles-dir", str(repo / "profiles"), *extra]


ALL = ["pg_dump", "pg_restore", "migrate.py", "main.py", "dbt run", "dbt test", "evaluate.py", "predict.py"]


def test_order_of_steps(repo, calls):
    assert runner.main(args(repo)) == 0
    assert labels(calls) == ALL
    ingest = calls[3][0]
    assert ingest[2] == "--raw-dir"
    assert Path(ingest[3]).parent == repo / "backups" / "raw"
    assert calls[0][0][-1].startswith(str(repo / "backups" / "fpl_test_"))
    assert calls[4][0][-2:] == ["--profiles-dir", str(repo / "profiles")]
    assert [o["cwd"].name for _, o in calls[2:]] == ["01-db", "01-db", "02-dbt", "02-dbt", "03-ml", "03-ml"]


@pytest.mark.parametrize("word, ran", [("pg_restore", 2), ("main.py", 4), ("test", 6), ("predict.py", 8)])
def test_stops_at_the_first_failure_with_its_code(repo, calls, capsys, word, ran):
    calls.fail = word
    assert runner.main(args(repo)) == 3
    assert labels(calls) == ALL[:ran]
    assert "exit code 3" in capsys.readouterr().err


def test_hint_only_once_the_payload_exists(repo, calls, capsys):
    calls.fail = "migrate.py"   # before the fetch: there is nothing to repeat from
    runner.main(args(repo))
    assert "--from-raw" not in capsys.readouterr().err
    calls.fail = "predict.py"
    runner.main(args(repo))
    assert "--from-raw backups/raw/" in capsys.readouterr().err


def test_from_raw(repo, calls):
    assert runner.main(args(repo, "--from-raw", str(repo / "saved"))) == 0
    assert calls[3][0][1:] == ["main.py", "--from-raw", str(repo / "saved")]


def test_no_backup(repo, calls):
    assert runner.main(args(repo, "--no-backup")) == 0
    assert labels(calls) == ALL[2:]


@pytest.mark.parametrize("field, value", [("host", "db.example.com"), ("port", 6543), ("dbname", "fpl_other")])
def test_profile_mismatch_is_refused(repo, calls, capsys, field, value):
    write_profile(repo / "profiles", **{field: value})
    assert runner.main(args(repo)) == 1
    assert calls == []
    err = capsys.readouterr().err
    assert "nothing was run" in err and PASSWORD not in err and USER not in err


def test_default_profile_is_the_one_in_02_dbt(repo, calls):
    write_profile(repo / "02-dbt", dbname="fpl_other")
    assert runner.main([]) == 1
    assert calls == []


def test_unreadable_profile_is_refused_without_quoting_it(repo, calls, capsys):
    (repo / "profiles" / "profiles.yml").write_text(f"fpl_gaffer: [password: {PASSWORD}\n")
    assert runner.main(args(repo)) == 1
    assert calls == []
    assert PASSWORD not in capsys.readouterr().err


def test_jinja_profile_is_accepted(repo, calls, capsys):
    write_profile(repo / "profiles", host="{{ env_var('H') }}", dbname="{{ env_var('D') }}")
    assert runner.main(args(repo)) == 0
    assert labels(calls) == ALL
    assert "cannot be compared" in capsys.readouterr().out


def test_database_url_from_dot_env(repo, calls, monkeypatch):
    monkeypatch.delenv("database_url")
    (repo / ".env").write_text(f"database_url={URL}\n")
    assert runner.main(args(repo)) == 0
    assert calls[-1][1]["env"]["database_url"] == URL


def test_no_secret_in_output_or_arguments(repo, calls, capsys):
    calls.fail = "pg_dump"
    calls.stderr = f'FATAL: password authentication failed for user "{USER}" ({PASSWORD})'
    runner.main(args(repo))
    calls.fail = None
    runner.main(args(repo))
    runner.main(args(repo, "--dry-run"))
    output = "".join(capsys.readouterr())
    arguments = " ".join(part for command, _ in calls for part in command)
    for secret in (PASSWORD, USER, URL):
        assert secret not in output
        assert secret not in arguments
    assert calls[0][1]["env"]["PGPASSWORD"] == PASSWORD


def test_dry_run_starts_nothing(repo, calls, capsys):
    assert runner.main(args(repo, "--dry-run")) == 0
    assert calls == []
    assert not (repo / "backups").exists()
    out = capsys.readouterr().out
    assert "Step 6/6: predict" in out and "dbt.cli.main test" in out
