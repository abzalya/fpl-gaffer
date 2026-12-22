"""The weekly run: one command, from the FPL payload to stored predictions.

    .venv/bin/python scripts/run_gameweek.py                     # fetch and run everything
    .venv/bin/python scripts/run_gameweek.py --from-raw DIR      # repeat from a saved payload, no network
    .venv/bin/python scripts/run_gameweek.py --dry-run           # print the commands, run nothing

Steps: backup, migrate, ingest, features (dbt run, dbt test), evaluate, predict.
The first failing step stops the run, and its exit code is the exit code of this script.
Before the first step, the dbt profile is checked against database_url, so that dbt
and the Python steps cannot write to different databases.

Training is not part of the weekly run. To train and promote a model:

    cd 03-ml && python main.py, then python promote.py --run-id ID
"""

import argparse
import os
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD_FILES = ("bootstrap.json", "players.json")


class Refused(RuntimeError):
    """The run must not start."""


def read_database_url() -> str:
    """The environment first, then .env, as load_dotenv() gives it to the steps."""
    if "database_url" in os.environ:
        value = os.environ["database_url"]
    else:
        value = dotenv_values(ROOT / ".env").get("database_url")
    if not value:
        raise Refused("database_url is not set (environment or .env)")
    return value


def parse_url(value: str):
    try:
        url = make_url(value)
    except Exception:
        raise Refused("database_url cannot be parsed") from None   # the error would quote it
    if not url.database:
        raise Refused("database_url names no database")
    return url


def _host(host) -> str:
    host = str(host or "").strip().lower()
    # A socket directory is the local server.
    return "localhost" if not host or host.startswith("/") or host == "127.0.0.1" else host


def url_target(url) -> dict:
    return {
        "host": _host(url.host or url.query.get("host") or os.environ.get("PGHOST")),
        "port": str(url.port or url.query.get("port") or os.environ.get("PGPORT") or 5432),
        "database": url.database,
    }


def profiles_file(profiles_dir: Path | None) -> Path:
    """The profiles.yml that dbt, run inside 02-dbt, would read."""
    dbt_dir = ROOT / "02-dbt"
    if profiles_dir is None and os.environ.get("DBT_PROFILES_DIR"):
        profiles_dir = dbt_dir / os.environ["DBT_PROFILES_DIR"]
    if profiles_dir is None:
        profiles_dir = dbt_dir if (dbt_dir / "profiles.yml").is_file() else Path.home() / ".dbt"
    return profiles_dir / "profiles.yml"


def _is_jinja(value) -> bool:
    return isinstance(value, str) and "{{" in value


def check_dbt_target(url, profiles_dir: Path | None) -> list[str]:
    """Refuse when dbt would use another database. Returns notes on what cannot be compared."""
    path = profiles_file(profiles_dir)
    try:
        name = yaml.safe_load((ROOT / "02-dbt" / "dbt_project.yml").read_text())["profile"]
        profile = yaml.safe_load(path.read_text())[name]
        target = os.environ.get("DBT_TARGET") or profile.get("target", "default")
        if _is_jinja(target):
            return [f"dbt target in {path} is a Jinja value: the database of dbt cannot be compared."]
        output = profile["outputs"][target]
        given = {
            "host": output["host"],
            "port": output.get("port", 5432),
            "database": output.get("dbname", output.get("database")),
        }
    except Exception:
        # No details: a YAML error quotes the file, which holds a password.
        raise Refused(f"cannot read the dbt profile and target from {path}") from None

    wanted = url_target(url)
    notes, differences = [], []
    for field, value in given.items():
        if _is_jinja(value):
            notes.append(f"dbt {field} is a Jinja value and cannot be compared with database_url.")
            continue
        value = _host(value) if field == "host" else str(value)
        if value == wanted[field]:
            continue
        if field == "database":
            differences.append(f"database (database_url: {wanted[field]}, dbt: {value})")
        else:
            differences.append(field)
    if differences:
        raise Refused(
            f"database_url and the dbt profile in {path} differ in {', '.join(differences)}. "
            "Point both at the same database (--profiles-dir)."
        )
    return notes


def pg_environment(url) -> dict:
    """Connection for pg_dump, so that it never appears on a command line."""
    values = {
        "PGHOST": url.host or url.query.get("host"),
        "PGPORT": url.port or url.query.get("port"),
        "PGUSER": url.username,
        "PGPASSWORD": url.password,
        "PGDATABASE": url.database,
        "PGSSLMODE": url.query.get("sslmode"),
    }
    return {**os.environ, **{key: str(value) for key, value in values.items() if value}}


def build_steps(args, url_value: str, url, stamp: str) -> list[dict]:
    python = sys.executable
    env = {**os.environ, "database_url": url_value}
    db, dbt, ml = ROOT / "01-db", ROOT / "02-dbt", ROOT / "03-ml"

    def step(name, cwd, *commands, step_env=env, secret=False):
        return {"name": name, "cwd": cwd, "commands": list(commands), "env": step_env, "secret": secret}

    steps = []
    if not args.no_backup:
        database = re.sub(r"[^A-Za-z0-9_-]", "_", url.database)
        dump = ROOT / "backups" / f"{database}_{stamp}.dump"
        steps.append(step("backup", ROOT,
                          ["pg_dump", "-Fc", "-f", str(dump)],
                          ["pg_restore", "--list", str(dump)],
                          step_env=pg_environment(url), secret=True))

    if args.from_raw:
        ingest = [python, "main.py", "--from-raw", str(args.from_raw)]
    else:
        ingest = [python, "main.py", "--raw-dir", str(ROOT / "backups" / "raw" / stamp)]
    profiles = ["--profiles-dir", str(args.profiles_dir)] if args.profiles_dir else []

    steps += [
        step("migrate", db, [python, "migrate.py"]),
        step("ingest", db, ingest),
        step("features", dbt,
             [python, "-m", "dbt.cli.main", "run", *profiles],
             [python, "-m", "dbt.cli.main", "test", *profiles]),
        step("evaluate", ml, [python, "evaluate.py"]),
        step("predict", ml, [python, "predict.py"]),
    ]
    return steps


def run_command(command: list[str], step: dict) -> int:
    options = {"cwd": step["cwd"], "env": step["env"]}
    if step["secret"]:
        # Postgres errors can name the user: capture them and mask.
        options.update(stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        result = subprocess.run(command, **options)
    except FileNotFoundError:
        print(f"Command not found: {command[0]}", file=sys.stderr)
        return 127
    if step["secret"] and result.stderr:
        message = result.stderr
        for key in ("PGPASSWORD", "PGUSER"):
            if step["env"].get(key):
                message = message.replace(f'"{step["env"][key]}"', '"***"')
        if step["env"].get("PGPASSWORD"):
            message = message.replace(step["env"]["PGPASSWORD"], "***")
        print(message.rstrip(), file=sys.stderr)
    code = result.returncode
    return 128 - code if code < 0 else code   # killed by a signal


def run_step(step: dict) -> int:
    if step["name"] == "backup":
        Path(step["commands"][0][-1]).parent.mkdir(parents=True, exist_ok=True)
    for command in step["commands"]:
        code = run_command(command, step)
        if code:
            return code
    if step["name"] == "backup":
        print(f"Backup written and listed: {step['commands'][0][-1]}")
    return 0


def repeat_hint(args, stamp: str) -> str | None:
    """How to run again without fetching, once the payload of this run is on disk."""
    raw = ROOT / "backups" / "raw" / stamp
    if args.from_raw or not all((raw / name).is_file() for name in PAYLOAD_FILES):
        return None
    command = ["python", "scripts/run_gameweek.py", "--from-raw", f"backups/raw/{stamp}"]
    if args.profiles_dir:
        command += ["--profiles-dir", str(args.profiles_dir)]
    if args.no_backup:
        command.append("--no-backup")
    return f"The payload is saved. To repeat without fetching again: {shlex.join(command)}"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="FPL Gaffer — weekly run")
    parser.add_argument("--from-raw", type=Path, help="load a saved payload instead of fetching")
    parser.add_argument("--profiles-dir", type=Path, help="dbt profiles directory")
    parser.add_argument("--no-backup", action="store_true", help="skip the pg_dump backup")
    parser.add_argument("--dry-run", action="store_true", help="print the steps, run nothing")
    args = parser.parse_args(argv)
    # The steps run in other directories.
    if args.from_raw:
        args.from_raw = args.from_raw.resolve()
    if args.profiles_dir:
        args.profiles_dir = args.profiles_dir.resolve()
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        url_value = read_database_url()
        url = parse_url(url_value)
        notes = check_dbt_target(url, args.profiles_dir)
    except Refused as error:
        print(f"Refused, nothing was run: {error}", file=sys.stderr)
        return 1

    print(f"Database: {url.database}")
    for note in notes:
        print(f"Note: {note}")

    steps = build_steps(args, url_value, url, stamp)
    for number, step in enumerate(steps, 1):
        print(f"\n=== Step {number}/{len(steps)}: {step['name']} ===", flush=True)
        if args.dry_run:
            for command in step["commands"]:
                print(f"  (in {os.path.relpath(step['cwd'], ROOT)}) {shlex.join(command)}")
            continue
        started = time.monotonic()
        code = run_step(step)
        duration = time.monotonic() - started
        if code:
            print(f"--- {step['name']}: FAILED after {duration:.1f}s", flush=True)
            print(f"Stopped: step '{step['name']}' failed with exit code {code}.", file=sys.stderr)
            hint = repeat_hint(args, stamp)
            if hint:
                print(hint, file=sys.stderr)
            return code
        print(f"--- {step['name']}: ok in {duration:.1f}s", flush=True)

    print("\nDry run: nothing was run." if args.dry_run else "\nAll steps passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
