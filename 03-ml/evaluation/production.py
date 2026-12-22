"""Predictions of the current production recipe, refitted for each fold.

The recipe (algorithm, feature columns, config) comes from the production rows of
ml.model_artefacts, not from config.yaml.
"""

import hashlib
import re
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from training.random_forest import _build_model, preprocess

FEATURES_TABLE = "processed.player_gw_features"
CACHE_DIR = Path(__file__).parent / "predictions"
OUTPUT_COLS = ["season_id", "target_gw", "horizon", "opta_code", "predicted_points"]
# processed features can hold two rows for a double gameweek; the cumulative
# totals put the later one last and make the row order reproducible.
ROW_ORDER = ["season_id", "gameweek_id", "opta_code", "minutes_season_total", "pts_season_total"]


def load_recipe(engine, horizon: int) -> dict:
    query = text("""
        SELECT run_id, algorithm, feature_cols, config_snapshot
        FROM ml.model_artefacts
        WHERE horizon = :horizon AND is_production = TRUE
        ORDER BY promoted_at DESC
        LIMIT 1
    """)
    with engine.connect() as conn:
        row = conn.execute(query, {"horizon": horizon}).mappings().fetchone()
    if row is None:
        raise RuntimeError(f"No production model for horizon h{horizon}")
    if row["algorithm"] != "random_forest":
        raise RuntimeError(f"Unsupported production algorithm: {row['algorithm']}")
    return dict(row)


def check_table(table: str) -> str:
    if not re.fullmatch(r"[a-z_]+\.[a-z_]+", table):
        raise ValueError(f"Invalid table name: {table!r}")
    return table


def fingerprint(values) -> str:
    """8 hex digits identifying a tuple of summary values."""
    return hashlib.md5("|".join(str(v) for v in values).encode()).hexdigest()[:8]


def table_fingerprint(engine, table: str, horizon: int) -> str:
    """Fingerprint of the feature table: rows, columns, last gameweek and the target."""
    schema, name = check_table(table).split(".")
    target = f"pts_target_h{int(horizon)}"
    query = text(f"""
        SELECT COUNT(*),
               (SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = :schema AND table_name = :name),
               MAX(season_id * 100 + gameweek_id),
               COUNT({target}),
               SUM({target})
        FROM {table}
    """)
    with engine.connect() as conn:
        row = conn.execute(query, {"schema": schema, "name": name}).one()
    return fingerprint(row)


def train_rows(features: pd.DataFrame, season: int, v: int, horizon: int, purge: bool = True):
    """Rows usable for training at feature gameweek v of a season.

    purge keeps rows of the same season only if gameweek_id + horizon <= v.
    Without it, rows with gameweek_id < v are used, as in training/random_forest.py.
    """
    gameweek = features["gameweek_id"]
    in_season = (gameweek + horizon <= v) if purge else (gameweek < v)
    usable = (features["season_id"] < season) | ((features["season_id"] == season) & in_season)
    return features[usable & features[f"pts_target_h{horizon}"].notna()]


def test_rows(features: pd.DataFrame, season: int, v: int) -> pd.DataFrame:
    """Each player's latest row at or before v in the season."""
    rows = features[(features["season_id"] == season) & (features["gameweek_id"] <= v)]
    return rows.sort_values(ROW_ORDER, kind="stable").drop_duplicates("opta_code", keep="last")


test_rows.__test__ = False  # not a pytest test


def fit_fold(features, recipe, season: int, target: int, horizon: int, purge: bool = True):
    feature_cols = recipe["feature_cols"]
    config = recipe["config_snapshot"]
    cat_cols = config["features"].get("categorical_str", [])
    v = target - horizon

    train = train_rows(features, season, v, horizon, purge)
    test = test_rows(features, season, v)
    model = _build_model(config["model"]["hyperparameters"])
    model.fit(preprocess(train[feature_cols], cat_cols), train[f"pts_target_h{horizon}"])

    return pd.DataFrame({
        "season_id": season,
        "target_gw": target,
        "horizon": horizon,
        "opta_code": test["opta_code"].to_numpy(),
        "predicted_points": model.predict(preprocess(test[feature_cols], cat_cols)),
    })


def predict(engine, horizon: int, folds, table: str = FEATURES_TABLE, purge: bool = True,
            cache_dir: Path = CACHE_DIR) -> pd.DataFrame:
    """Predictions for the folds, fitting only those not already cached.

    The cache is keyed by model run, table, purge, horizon and a fingerprint of the
    table's content.
    """
    table = check_table(table)
    recipe = load_recipe(engine, horizon)
    mode = "purged" if purge else "unpurged"
    cache = Path(cache_dir) / (
        f"production_{str(recipe['run_id'])[:8]}_{table}_{mode}_h{horizon}_"
        f"{table_fingerprint(engine, table, horizon)}.csv"
    )
    done = pd.read_csv(cache) if cache.exists() else pd.DataFrame(columns=OUTPUT_COLS)
    have = set(zip(done["season_id"], done["target_gw"]))
    missing = [fold for fold in folds if fold not in have]

    if missing:
        features = pd.read_sql(f"SELECT * FROM {table}", engine)
        features = features.sort_values(ROW_ORDER, kind="stable").reset_index(drop=True)
        cache.parent.mkdir(parents=True, exist_ok=True)
        for i, (season, target) in enumerate(missing, 1):
            fold = fit_fold(features, recipe, season, target, horizon, purge)
            done = fold if done.empty else pd.concat([done, fold], ignore_index=True)
            done.to_csv(cache, index=False)
            print(f"production h{horizon}: fitted season {season} GW{target} "
                  f"({i}/{len(missing)})", flush=True)

    wanted = pd.DataFrame(folds, columns=["season_id", "target_gw"])
    return done.merge(wanted, on=["season_id", "target_gw"])[OUTPUT_COLS]
