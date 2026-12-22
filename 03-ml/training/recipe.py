"""A model recipe: which columns, which rows, which label, how to fit.

Shared by training and evaluation. A recipe is a YAML file (or a stored config
snapshot); a new algorithm also needs a module with preprocess, fit and
feature_importances, listed in training/registry.py.
"""

import pandas as pd

from serving.model import algorithm_module, model_inputs


def feature_columns(config: dict, columns, horizon: int) -> list[str]:
    """Model input columns, in order.

    With features.include, that list with {h} replaced by the horizon. Otherwise
    every column of `columns` that is not in features.exclude.
    """
    columns = list(columns)
    include = config["features"].get("include")
    if include is None:
        exclude = set(config["features"]["exclude"])
        return [c for c in columns if c not in exclude]

    selected = [name.replace("{h}", str(horizon)) for name in include]
    missing = [c for c in selected if c not in columns]
    if missing:
        raise ValueError(f"Feature columns missing for h{horizon}: {', '.join(missing)}")
    return selected


def training_rows(features: pd.DataFrame, horizon: int, season: int | None = None,
                  v: int | None = None) -> pd.DataFrame:
    """Rows with a target and at least one match in the target gameweek.

    With season and v (training at feature gameweek v of a season), only rows whose
    label was known then: earlier seasons, or gameweek_id + horizon <= v.
    """
    usable = features[f"pts_target_h{horizon}"].notna() & (features[f"fixture_count_h{horizon}"] > 0)
    if (season is None) != (v is None):
        raise ValueError("Give season and v together")
    if season is not None:
        known = (features["season_id"] == season) & (features["gameweek_id"] + horizon <= v)
        usable &= (features["season_id"] < season) | known
    return features[usable]


def per_match_target(rows: pd.DataFrame, horizon: int) -> pd.Series:
    """Points per match of the target gameweek."""
    return rows[f"pts_target_h{horizon}"].astype(float) / rows[f"fixture_count_h{horizon}"]


def fit_model(config: dict, feature_cols: list[str], rows: pd.DataFrame, horizon: int):
    """Fit the config's algorithm on training_rows output to predict one match."""
    algorithm = config["model"]["algorithm"]
    return algorithm_module(algorithm).fit(
        model_inputs(algorithm, feature_cols, config, rows),
        per_match_target(rows, horizon),
        rows[f"minutes_target_h{horizon}"] > 0,
        config["model"]["hyperparameters"],
    )
