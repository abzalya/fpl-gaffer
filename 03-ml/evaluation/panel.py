"""Evaluation panel: one row per (season_id, target_gw, opta_code) for a horizon."""

import pandas as pd

HISTORY_COLS = [
    "opta_code", "season_id", "gameweek_id", "fixture_id", "opponent_team_id",
    "was_home", "total_points", "minutes", "ict_index", "value",
]

PANEL_COLS = [
    "season_id", "target_gw", "opta_code", "position", "actual", "minutes_actual",
    "active", "fixture_count", "pts_rolling_3", "minutes_rolling_3",
    "ict_index_rolling_3", "price",
]

ROLLING_ROWS = 3
ACTIVE_ROWS = 5


def load_history(engine) -> pd.DataFrame:
    return pd.read_sql(
        f"SELECT {', '.join(HISTORY_COLS)} FROM archive.player_gw_history", engine
    )


def load_positions(engine) -> pd.DataFrame:
    return pd.read_sql(
        "SELECT DISTINCT opta_code, season_id, element_type FROM archive.player_snapshots",
        engine,
    )


def load_completed(engine) -> dict[int, int]:
    """{season_id: last finished gameweek}. History also has rows for a gameweek in progress."""
    rows = pd.read_sql(
        "SELECT season_id, MAX(gameweek_id) AS last FROM archive.gameweeks "
        "WHERE finished = true GROUP BY season_id",
        engine,
    )
    return {int(season): int(last) for season, last in zip(rows["season_id"], rows["last"])}


def _fixtures(history: pd.DataFrame) -> pd.DataFrame:
    """Teams of each fixture: an away row names the home team as opponent, and vice versa."""
    keys = ["season_id", "fixture_id"]
    was_home = history["was_home"].astype(bool)
    home = history[~was_home].groupby(keys)["opponent_team_id"].first().rename("home_team")
    away = history[was_home].groupby(keys)["opponent_team_id"].first().rename("away_team")
    gameweek = history.groupby(keys)["gameweek_id"].first()
    return pd.concat([gameweek, home, away], axis=1).reset_index()


def _player_gameweeks(history: pd.DataFrame, fixtures: pd.DataFrame) -> pd.DataFrame:
    """One row per player-gameweek, sorted by season, player and gameweek."""
    rows = history.merge(
        fixtures[["season_id", "fixture_id", "home_team", "away_team"]],
        on=["season_id", "fixture_id"], how="left",
    )
    rows["team"] = rows["home_team"].where(rows["was_home"].astype(bool), rows["away_team"])
    rows["ict_index"] = rows["ict_index"].astype(float)
    rows["value"] = rows["value"].astype(float)
    rows = rows.sort_values(["season_id", "opta_code", "gameweek_id", "fixture_id"])
    return rows.groupby(["season_id", "opta_code", "gameweek_id"], as_index=False).agg(
        points=("total_points", "sum"),
        minutes=("minutes", "sum"),
        ict=("ict_index", "sum"),
        fixtures=("fixture_id", "size"),
        price=("value", "last"),
        team=("team", "last"),
    )


def build_panel(history, positions, horizon: int, folds) -> pd.DataFrame:
    """Information up to gameweek v = target - horizon; outcomes from the target gameweek."""
    fixtures = _fixtures(history)
    weeks = _player_gameweeks(history, fixtures)
    position = positions.drop_duplicates(["season_id", "opta_code"]).set_index(
        ["season_id", "opta_code"]
    )["element_type"]

    frames = []
    for season, target in folds:
        season_weeks = weeks[weeks["season_id"] == season]
        past = season_weeks[season_weeks["gameweek_id"] <= target - horizon]
        now = season_weeks[season_weeks["gameweek_id"] == target].set_index("opta_code")
        if now.empty:
            raise ValueError(f"No history for season {season} gameweek {target}")
        if past.empty:
            continue

        by_player = past.groupby("opta_code")
        rolling = by_player.tail(ROLLING_ROWS).groupby("opta_code")[
            ["points", "minutes", "ict", "fixtures"]
        ].sum()
        active = by_player.tail(ACTIVE_ROWS).groupby("opta_code")["minutes"].sum() > 0
        latest = by_player.tail(1).set_index("opta_code").sort_index()
        pool = latest.index

        if latest["team"].isna().any():
            raise ValueError(f"Cannot derive every player's team in season {season}")
        target_fixtures = fixtures[
            (fixtures["season_id"] == season) & (fixtures["gameweek_id"] == target)
        ]
        team_fixtures = pd.concat(
            [target_fixtures["home_team"], target_fixtures["away_team"]]
        ).value_counts()

        frame = pd.DataFrame(index=pool)
        frame["season_id"] = season
        frame["target_gw"] = target
        frame["position"] = position.reindex(
            pd.MultiIndex.from_arrays([[season] * len(pool), pool])
        ).to_numpy()
        frame["actual"] = now["points"].reindex(pool, fill_value=0).astype(float)
        frame["minutes_actual"] = now["minutes"].reindex(pool, fill_value=0).astype(float)
        frame["active"] = active.reindex(pool)
        frame["fixture_count"] = latest["team"].map(team_fixtures).fillna(0).astype(int)
        frame["pts_rolling_3"] = rolling["points"] / rolling["fixtures"]
        frame["minutes_rolling_3"] = rolling["minutes"] / rolling["fixtures"]
        frame["ict_index_rolling_3"] = rolling["ict"] / rolling["fixtures"]
        frame["price"] = latest["price"]
        frames.append(frame.reset_index())

    panel = pd.concat(frames, ignore_index=True)
    if panel["position"].isna().any():
        raise ValueError("Some pool players have no position in player_snapshots")
    panel["position"] = panel["position"].astype(int)
    return panel[PANEL_COLS]
