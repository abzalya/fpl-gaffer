# Load the featuresfrom processed.player_gw_features.
# Returns a DataFrame sorted by (season_id, gameweek_id) ready for walk-forward training.
# Version: 1.1.0

import pandas as pd
from sqlalchemy import text

from db.engine import engine
from serving.model import ServingError


def load_features(horizon: int): #all training rows where target is not null. 
    
    target_col = f"pts_target_h{horizon}" #target column name depends on horizon

    query = f"""
        SELECT *
        FROM processed.player_gw_features
        WHERE {target_col} IS NOT NULL
        ORDER BY season_id ASC, gameweek_id ASC
    """

    df = pd.read_sql(query, engine)
    return df


def _scalar(query: str, **params):
    with engine.connect() as conn:
        return conn.execute(text(query), params).scalar()


def load_latest_features() -> tuple[pd.DataFrame, int, int]:
    """Rows to predict on: (features, season_id, gameweek).

    Every row of the current season's latest feature gameweek, which must be the
    last finished gameweek that was ingested.
    """
    season_id = _scalar("SELECT MAX(id) FROM public.seasons WHERE is_current")
    if season_id is None:
        raise ServingError("No current season in public.seasons")

    gameweek = _scalar(
        "SELECT MAX(gameweek_id) FROM processed.player_gw_features WHERE season_id = :season_id",
        season_id=season_id,
    )
    if gameweek is None:
        raise ServingError(f"No features for season {season_id}: run dbt first")

    finished = _scalar(
        "SELECT MAX(gameweek_id) FROM archive.gameweeks WHERE season_id = :season_id AND finished",
        season_id=season_id,
    )
    if gameweek != finished:
        raise ServingError(
            f"Features are for GW{gameweek} but the ingested data is finished to GW{finished} "
            "(features are older than the ingested data, run dbt)"
        )

    query = text("""
        SELECT *
        FROM processed.player_gw_features
        WHERE season_id = :season_id AND gameweek_id = :gameweek
        ORDER BY opta_code
    """)
    features = pd.read_sql(query, engine, params={"season_id": season_id, "gameweek": gameweek})
    return features, int(season_id), int(gameweek)


def load_availability(season_id: int) -> pd.DataFrame:
    """status and chance_of_playing_next_round from each player's latest snapshot, by opta_code."""
    query = text("""
        SELECT DISTINCT ON (opta_code) opta_code, status, chance_of_playing_next_round
        FROM archive.player_snapshots
        WHERE season_id = :season_id AND opta_code IS NOT NULL
        ORDER BY opta_code, fetched_gameweek_id DESC, fetched_at DESC
    """)
    return pd.read_sql(query, engine, params={"season_id": season_id}, index_col="opta_code")


def load_last_gameweek(season_id: int) -> int:
    """Number of the season's final gameweek."""
    return _scalar(
        "SELECT MAX(gameweek_id) FROM public.gameweeks WHERE season_id = :season_id",
        season_id=season_id,
    )


def load_deadline(season_id: int, gameweek: int):
    """Deadline of a gameweek (timezone-aware), or None."""
    return _scalar(
        "SELECT deadline_time FROM public.gameweeks "
        "WHERE season_id = :season_id AND gameweek_id = :gameweek",
        season_id=season_id, gameweek=gameweek,
    )


def load_player_names(season_id: int) -> pd.Series:
    """web_name by opta_code."""
    query = text("SELECT opta_code, web_name FROM public.players WHERE season_id = :season_id")
    return pd.read_sql(query, engine, params={"season_id": season_id}, index_col="opta_code")["web_name"]
