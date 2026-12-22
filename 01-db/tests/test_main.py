from unittest.mock import MagicMock

import pytest

import main
from payload import build_payload
from pipeline.load import load_all


@pytest.fixture
def mocks(monkeypatch):
    """Replace the engine, the loader and the two fetch functions."""
    payload = build_payload()

    async def bootstrap(client):
        return payload["bootstrap"]

    async def details(client, player_ids):
        return [payload["players"][pid] for pid in player_ids]

    engine, load_all = MagicMock(), MagicMock(return_value={})
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "load_all", load_all)
    monkeypatch.setattr(main, "fetch_bootstrap_static", bootstrap)
    monkeypatch.setattr(main, "fetch_all_player_details", details)
    return payload, engine, load_all


@pytest.mark.parametrize("year, season", [(2025, 25), (2026, 26)])
def test_season_comes_from_gameweek_1_deadline(year, season):
    assert main.season_id_from_bootstrap(build_payload(year)["bootstrap"]) == season


def test_success_loads_once_in_one_transaction(mocks):
    _, engine, load_all = mocks
    assert main.main([]) == 0
    engine.begin.assert_called_once_with()
    load_all.assert_called_once()


def test_failing_player_exits_1_and_writes_nothing(mocks, capsys, tmp_path):
    payload, engine, load_all = mocks
    payload["players"][3] = RuntimeError("timeout")
    assert main.main(["--raw-dir", str(tmp_path)]) == 1
    assert "3" in capsys.readouterr().err
    load_all.assert_not_called()
    assert engine.mock_calls == []
    assert list(tmp_path.iterdir()) == []


def test_no_current_event_exits_2(mocks, capsys):
    payload, engine, load_all = mocks
    for event in payload["bootstrap"]["events"]:
        event["is_current"] = False
    assert main.main([]) == 2
    assert "current gameweek" in capsys.readouterr().err
    load_all.assert_not_called()
    assert engine.mock_calls == []


def test_load_error_is_not_swallowed(mocks):
    _, _, load_all = mocks
    load_all.side_effect = ValueError("bad")
    with pytest.raises(ValueError):
        main.main([])


def test_fetch_only_never_touches_the_engine(mocks, tmp_path):
    _, engine, load_all = mocks
    assert main.main(["--fetch-only", "--raw-dir", str(tmp_path / "raw")]) == 0
    assert engine.mock_calls == []
    load_all.assert_not_called()


@pytest.mark.parametrize("argv", [["--fetch-only"], ["--from-raw", "a", "--raw-dir", "b"],
                                  ["--from-raw", "a", "--fetch-only"]])
def test_bad_argument_combinations_are_usage_errors(mocks, argv):
    with pytest.raises(SystemExit) as exit_info:
        main.main(argv)
    assert exit_info.value.code == 2


def test_save_and_from_raw_round_trip(mocks, tmp_path, monkeypatch):
    payload, _, load_all = mocks
    assert main.main(["--fetch-only", "--raw-dir", str(tmp_path)]) == 0
    assert main.read_payload(tmp_path) == payload

    async def no_network():
        raise AssertionError("--from-raw must not fetch")

    monkeypatch.setattr(main, "fetch_payload", no_network)
    assert main.main(["--from-raw", str(tmp_path)]) == 0
    assert load_all.call_args.args[1] == payload


def test_raw_files_are_never_overwritten(mocks, tmp_path):
    (tmp_path / "players.json").write_text("keep")
    with pytest.raises(FileExistsError):
        main.main(["--raw-dir", str(tmp_path)])
    assert (tmp_path / "players.json").read_text() == "keep"


@pytest.mark.parametrize("name", ["events", "teams", "elements"])
def test_empty_bootstrap_list_raises_before_any_write(name):
    payload, conn = build_payload(), MagicMock()
    payload["bootstrap"][name] = []
    with pytest.raises(ValueError, match=name):
        load_all(conn, payload)
    conn.execute.assert_not_called()


@pytest.mark.parametrize("key", ["fixtures", "history"])
def test_summary_without_a_key_raises_before_any_write(key):
    payload, conn = build_payload(), MagicMock()
    del payload["players"][4][key]   # the last player: all are checked before any write
    with pytest.raises(ValueError, match=key):
        load_all(conn, payload)
    conn.execute.assert_not_called()
