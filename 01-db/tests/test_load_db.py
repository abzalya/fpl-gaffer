# Needs TEST_DATABASE_URL: a migrated *_scratch database. Everything is rolled back.
import pytest
from sqlalchemy import func, select

from db.schema import public_seasons, player_future_fixtures, player_gw_history
from payload import OPTA_BASE, build_payload, club_summary
from pipeline.load import load_all


def season_counts(conn, table, season_id):
    return conn.execute(select(func.count()).select_from(table).where(table.c.season_id == season_id)).scalar()


def archive_counts(conn, season_id):
    return tuple(season_counts(conn, t, season_id) for t in (player_future_fixtures, player_gw_history))


def fixtures_of(conn, player_id):
    """{fixture_id: gameweek} of one synthetic player in season 26."""
    t = player_future_fixtures
    rows = conn.execute(
        select(t.c.fixture_id, t.c.fixture_gameweek_id)
        .where(t.c.season_id == 26, t.c.opta_code == OPTA_BASE + player_id)
    ).all()
    assert len(rows) == len({r.fixture_id for r in rows}), "duplicate fixture rows"
    return {r.fixture_id: r.fixture_gameweek_id for r in rows}


def test_new_season_is_the_only_current_one_and_leaves_season_25_alone(db_conn):
    before = archive_counts(db_conn, 25)
    load_all(db_conn, build_payload(2026))
    t = public_seasons
    current = db_conn.execute(select(t).where(t.c.is_current)).all()
    assert [(s.id, s.name, s.start_year, s.end_year) for s in current] == [(26, "2026/27", 2026, 2027)]
    assert archive_counts(db_conn, 25) == before


def test_loading_twice_gives_the_same_counts(db_conn):
    first = load_all(db_conn, build_payload(2026))
    counts = archive_counts(db_conn, 26)
    assert load_all(db_conn, build_payload(2026)) == first
    assert archive_counts(db_conn, 26) == counts


def test_rescheduled_fixture_moves_instead_of_duplicating(db_conn):
    payload = build_payload(2026)
    load_all(db_conn, payload)
    assert fixtures_of(db_conn, 1)[5] == 4
    next(f for f in payload["players"][1]["fixtures"] if f["id"] == 5)["event"] = 3
    load_all(db_conn, payload)
    assert fixtures_of(db_conn, 1)[5] == 3


def test_former_club_fixtures_disappear(db_conn):
    payload = build_payload(2026)
    load_all(db_conn, payload)
    assert set(fixtures_of(db_conn, 1)) == {5, 6}
    payload["bootstrap"]["elements"][0]["team"] = 2
    payload["players"][1] = club_summary(2)
    load_all(db_conn, payload)
    assert set(fixtures_of(db_conn, 1)) == {4, 5, 7}


def test_loading_an_older_season_raises(db_conn):
    load_all(db_conn, build_payload(2026))
    with pytest.raises(ValueError, match="older season"):
        load_all(db_conn, build_payload(2025))


def test_rows_are_inserted_in_chunks(db_conn, monkeypatch):
    monkeypatch.setattr("pipeline.load.CHUNK_SIZE", 3)
    counts = load_all(db_conn, build_payload(2026))
    expected = sum(len(s["history"]) for s in build_payload(2026)["players"].values())
    assert counts["archive.player_gw_history"] == expected
