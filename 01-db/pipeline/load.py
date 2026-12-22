# Version: v1.2.0
# Every function takes an open SQLAlchemy connection and never commits:
# the caller owns the transaction, so a load is all-or-nothing.

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from db.schema import public_seasons, public_gameweeks, public_teams, public_players, gameweeks, teams, player_snapshots, player_future_fixtures, player_gw_history
from pipeline.clean import clean_future_fixture, clean_player_snapshot, clean_gameweeks, clean_gw_history, clean_team

CHUNK_SIZE = 1000


def season_id_from_bootstrap(bootstrap: dict) -> int:
    """Two-digit year of the gameweek 1 deadline: 2026-08-... -> 26."""
    first = next((e for e in bootstrap["events"] if e["id"] == 1), None)
    if first is None:
        raise ValueError("bootstrap data has no event with id 1")
    return int(first["deadline_time"][:4]) % 100


def current_gameweek_id(bootstrap: dict) -> int | None:
    return next((e["id"] for e in bootstrap["events"] if e["is_current"]), None)


def _upsert(conn, table, rows: list[dict], constraint: str) -> int:
    """Insert rows in chunks; on conflict update every column present in the rows."""
    for start in range(0, len(rows), CHUNK_SIZE):
        chunk = rows[start:start + CHUNK_SIZE]
        stmt = pg_insert(table).values(chunk)
        stmt = stmt.on_conflict_do_update(
            constraint=constraint,
            set_={col: stmt.excluded[col] for col in chunk[0]},
        )
        conn.execute(stmt)
    return len(rows)


def _only(row: dict, columns: set[str]) -> dict:
    return {k: v for k, v in row.items() if k in columns}


# PUBLIC SCHEMA
# 1. SEASON
def upsert_public_season(conn, season_id: int) -> int:
    """Make season_id the one current season. Refuses to go back to an older season."""
    newest = conn.execute(select(func.max(public_seasons.c.id))).scalar()
    if newest is not None and newest > season_id:
        raise ValueError(f"season {newest} already exists; refusing to load older season {season_id}")

    conn.execute(
        public_seasons.update().where(public_seasons.c.id != season_id).values(is_current=False)
    )
    start_year = 2000 + season_id
    values = {
        "id": season_id,
        "name": f"{start_year}/{(season_id + 1) % 100:02d}",
        "start_year": start_year,
        "end_year": start_year + 1,
        "is_current": True,
    }
    return _upsert(conn, public_seasons, [values], "uq_public_seasons_id")

# 2. GAMEWEEKS
def upsert_public_gameweeks(conn, gameweek_data: list[dict], season_id: int) -> int:
    columns = {"gameweek_id", "season_id", "finished", "is_current", "is_next", "average_entry_score", "deadline_time"}
    cleaned = [_only(clean_gameweeks(row, season_id), columns) for row in gameweek_data]
    return _upsert(conn, public_gameweeks, cleaned, "uq_public_gameweeks_gw_season")

# 3. TEAMS
def upsert_public_teams(conn, team_data: list[dict], season_id: int) -> int:
    columns = {"team_id", "season_id", "code", "name", "short_name"}
    cleaned = [_only(clean_team(row, season_id), columns) for row in team_data]
    return _upsert(conn, public_teams, cleaned, "uq_public_teams_id_season")

# 4. PLAYERS
def upsert_public_players(conn, player_data: list[dict], fetched_gameweek_id: int, season_id: int) -> int:
    columns = {"opta_code", "player_id", "season_id", "web_name", "first_name", "second_name", "team_id", "element_type", "status", "now_cost"}
    cleaned = [_only(clean_player_snapshot(row, fetched_gameweek_id, season_id), columns) for row in player_data]
    return _upsert(conn, public_players, cleaned, "uq_public_players_opta_season")

# ARCHIVE SCHEMA
# 1. GAMEWEEKS
def upsert_gameweeks(conn, gameweek_data: list[dict], season_id: int) -> int:
    cleaned = [clean_gameweeks(row, season_id) for row in gameweek_data]
    return _upsert(conn, gameweeks, cleaned, "uq_gameweeks_gw_season")

# 2. TEAMS
def upsert_teams(conn, team_data: list[dict], season_id: int) -> int:
    cleaned = [clean_team(row, season_id) for row in team_data]
    return _upsert(conn, teams, cleaned, "uq_teams_id_season")

# 3. PLAYERS SNAPSHOT
def upsert_player_snapshot(conn, player_data: list[dict], fetched_gameweek_id: int, season_id: int) -> int:
    cleaned = [clean_player_snapshot(row, fetched_gameweek_id, season_id) for row in player_data]
    return _upsert(conn, player_snapshots, cleaned, "uq_snapshots_player_fgw_season")

# 4. PLAYER FUTURE FIXTURES
def replace_future_fixtures(conn, player_data: list[dict], summaries: dict, fetched_gameweek_id: int,
                            season_id: int, last_finished_gw: int) -> int:
    """Replace this season's unplayed fixtures for all players.

    Rows of played gameweeks stay on purpose: they are the only record of fixture difficulty.
    Other seasons are never touched.
    """
    table = player_future_fixtures
    conn.execute(
        table.delete().where(
            table.c.season_id == season_id,
            or_(table.c.fixture_gameweek_id.is_(None), table.c.fixture_gameweek_id > last_finished_gw),
        )
    )
    cleaned = [
        clean_future_fixture(row, player["id"], fetched_gameweek_id, int(player["code"]), season_id)
        for player in player_data
        for row in summaries[player["id"]]["fixtures"]
    ]
    return _upsert(conn, table, cleaned, "uq_future_fixtures_player_fixture_season")

# 5. PLAYER GAMEWEEK HISTORY
def upsert_gw_history(conn, player_data: list[dict], summaries: dict, season_id: int) -> int:
    cleaned = [
        clean_gw_history(row, player["id"], int(player["code"]), season_id)
        for player in player_data
        for row in summaries[player["id"]]["history"]
    ]
    return _upsert(conn, player_gw_history, cleaned, "uq_history_player_fixture_season")


def load_all(conn, payload: dict) -> dict:
    """Load a whole payload on one connection. Returns row counts per table."""
    bootstrap, summaries = payload["bootstrap"], payload["players"]
    events, team_data, player_data = bootstrap["events"], bootstrap["teams"], bootstrap["elements"]

    # Refuse an incomplete payload before the first write: an empty list would still
    # delete the season's unplayed fixtures and look like a success.
    empty = [name for name in ("events", "teams", "elements") if not bootstrap[name]]
    if empty:
        raise ValueError(f"bootstrap data has empty list(s): {', '.join(empty)}")
    for player in player_data:
        missing = {"fixtures", "history"} - summaries[player["id"]].keys()
        if missing:
            raise ValueError(f"summary of player {player['id']} lacks: {', '.join(sorted(missing))}")

    season_id = season_id_from_bootstrap(bootstrap)
    gw_id = current_gameweek_id(bootstrap)
    if gw_id is None:
        raise ValueError("bootstrap data has no current gameweek")
    last_finished_gw = max((e["id"] for e in events if e["finished"]), default=0)

    return {
        "public.seasons": upsert_public_season(conn, season_id),
        "public.gameweeks": upsert_public_gameweeks(conn, events, season_id),
        "public.teams": upsert_public_teams(conn, team_data, season_id),
        "public.players": upsert_public_players(conn, player_data, gw_id, season_id),
        "archive.gameweeks": upsert_gameweeks(conn, events, season_id),
        "archive.teams": upsert_teams(conn, team_data, season_id),
        "archive.player_snapshots": upsert_player_snapshot(conn, player_data, gw_id, season_id),
        "archive.player_future_fixtures": replace_future_fixtures(
            conn, player_data, summaries, gw_id, season_id, last_finished_gw),
        "archive.player_gw_history": upsert_gw_history(conn, player_data, summaries, season_id),
    }
