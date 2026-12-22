"""Predictions of a model recipe, refitted for each fold.

A recipe is {name, algorithm, feature_cols, config_snapshot}. The production recipe
comes from the production rows of ml.model_artefacts; any other from a YAML config.
Predictions are per match, without the fixture or availability rules, and cached.
"""

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from serving.model import algorithm_module, predict_per_match
from training.recipe import feature_columns, fit_model, training_rows

FEATURES_TABLE = "processed.player_gw_features"
CACHE_DIR = Path(__file__).parent / "predictions"
OUTPUT_COLS = ["season_id", "target_gw", "horizon", "opta_code", "predicted_points"]
ROW_ORDER = ["season_id", "gameweek_id", "opta_code"]
# What the models are fitted to; part of the cache key.
LABELS = "per_match"


def production_recipe(engine, horizon: int) -> dict:
    query = text("""
        SELECT algorithm, feature_cols, config_snapshot
        FROM ml.model_artefacts
        WHERE horizon = :horizon AND is_production = TRUE
        ORDER BY promoted_at DESC
        LIMIT 1
    """)
    with engine.connect() as conn:
        row = conn.execute(query, {"horizon": horizon}).mappings().fetchone()
    if row is None:
        raise RuntimeError(f"No production model for horizon h{horizon}")
    algorithm_module(row["algorithm"])  # fails early if it is not registered
    return {"name": "production", **row}


def config_recipe(name: str, config: dict, columns, horizon: int) -> dict:
    return {
        "name": name,
        "algorithm": config["model"]["algorithm"],
        "feature_cols": feature_columns(config, columns, horizon),
        "config_snapshot": config,
    }


def check_table(table: str) -> str:
    if not re.fullmatch(r"[a-z_]+\.[a-z_]+", table):
        raise ValueError(f"Invalid table name: {table!r}")
    return table


@lru_cache(maxsize=None)
def load_table(engine, table: str = FEATURES_TABLE) -> pd.DataFrame:
    """The feature table in a reproducible order, read once per run."""
    features = pd.read_sql(f"SELECT * FROM {check_table(table)}", engine)
    return features.sort_values(ROW_ORDER, kind="stable").reset_index(drop=True)


def fingerprint(values) -> str:
    """8 hex digits identifying a tuple of summary values."""
    return hashlib.md5("|".join(str(v) for v in values).encode()).hexdigest()[:8]


def recipe_hash(recipe: dict, horizon: int) -> str:
    """8 hex digits of everything that defines the predictions; the name does not."""
    definition = {
        "algorithm": recipe["algorithm"],
        "feature_cols": recipe["feature_cols"],
        "hyperparameters": recipe["config_snapshot"]["model"]["hyperparameters"],
        "horizon": horizon,
        "labels": LABELS,
    }
    return fingerprint([json.dumps(definition, sort_keys=True)])


def table_fingerprint(engine, table: str, horizon: int) -> str:
    """Rows, columns, last gameweek, the target and a few feature sums."""
    schema, name = check_table(table).split(".")
    target = f"pts_target_h{int(horizon)}"
    query = text(f"""
        SELECT COUNT(*),
               (SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = :schema AND table_name = :name),
               MAX(season_id * 100 + gameweek_id),
               COUNT({target}),
               SUM({target}),
               SUM(minutes_rolling_5),
               SUM(ict_index_rolling_5),
               SUM(opponent_xg_for_6_h{int(horizon)})
        FROM {table}
    """)
    with engine.connect() as conn:
        row = conn.execute(query, {"schema": schema, "name": name}).one()
    return fingerprint(row)


def test_rows(features: pd.DataFrame, season: int, v: int) -> pd.DataFrame:
    """Every player's row of gameweek v."""
    return features[(features["season_id"] == season) & (features["gameweek_id"] == v)]


test_rows.__test__ = False  # not a pytest test


def fit_fold(features, recipe: dict, season: int, target: int, horizon: int) -> pd.DataFrame:
    feature_cols = recipe["feature_cols"]
    config = recipe["config_snapshot"]
    v = target - horizon

    model = fit_model(config, feature_cols, training_rows(features, horizon, season, v), horizon)
    test = test_rows(features, season, v)
    predicted = predict_per_match(model, recipe["algorithm"], feature_cols, config, test)

    return pd.DataFrame({
        "season_id": season,
        "target_gw": target,
        "horizon": horizon,
        "opta_code": test["opta_code"].to_numpy(),
        "predicted_points": predicted.to_numpy(),
    })


def predict(engine, recipe: dict, horizon: int, folds, table: str = FEATURES_TABLE,
            cache_dir: Path = CACHE_DIR) -> pd.DataFrame:
    """Per-match predictions for the folds, fitting only those not already cached."""
    table = check_table(table)
    cache = Path(cache_dir) / (
        f"{table}_h{horizon}_{table_fingerprint(engine, table, horizon)}_"
        f"{recipe_hash(recipe, horizon)}.csv"
    )
    done = pd.read_csv(cache) if cache.exists() else pd.DataFrame(columns=OUTPUT_COLS)
    have = set(zip(done["season_id"], done["target_gw"]))
    missing = [fold for fold in folds if fold not in have]

    if missing:
        features = load_table(engine, table)
        cache.parent.mkdir(parents=True, exist_ok=True)
        for i, (season, target) in enumerate(missing, 1):
            fold = fit_fold(features, recipe, season, target, horizon)
            done = fold if done.empty else pd.concat([done, fold], ignore_index=True)
            done.to_csv(cache, index=False)
            print(f"{recipe['name']} h{horizon}: fitted season {season} GW{target} "
                  f"({i}/{len(missing)})", flush=True)

    wanted = pd.DataFrame(folds, columns=["season_id", "target_gw"])
    return done.merge(wanted, on=["season_id", "target_gw"])[OUTPUT_COLS]
