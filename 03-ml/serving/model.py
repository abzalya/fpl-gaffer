"""Turns a fitted model and feature rows into predicted points."""

import importlib

import numpy as np
import pandas as pd

from serving.rules import availability_multiplier, fixture_multiplier
from training.registry import ALGORITHM_REGISTRY


class ServingError(RuntimeError):
    """An expected reason why predictions cannot be made."""


def predict_points(
    model,
    algorithm: str,
    feature_cols: list[str],
    config: dict,
    features: pd.DataFrame,
    horizon: int,
    availability: pd.DataFrame | None = None,
) -> pd.Series:
    """Predicted points for gameweek g + horizon, one per row of features.

    The model predicts one match; the fixture count scales that to the gameweek.
    availability is indexed by opta_code, with status and chance_of_playing_next_round.
    """
    count_col = f"fixture_count_h{horizon}"
    required = list(dict.fromkeys([*feature_cols, count_col]))
    if availability is not None:
        required.append("opta_code")
    missing = [c for c in required if c not in features.columns]
    if missing:
        raise ServingError(f"Feature columns missing for h{horizon}: {', '.join(missing)}")
    if features[count_col].isna().any():
        raise ServingError(f"{count_col} has NULL values")

    algo_module = importlib.import_module(ALGORITHM_REGISTRY[algorithm])
    X = algo_module.preprocess(
        features[feature_cols], config["features"].get("categorical_str", [])
    )
    # A boolean or numeric column with NULLs arrives as dtype object: make it float with NaN.
    for col in X.select_dtypes(include="object").columns:
        X[col] = X[col].where(X[col].notna(), np.nan).astype(float)

    points = pd.Series(model.predict(X), index=features.index, dtype=float)
    points *= fixture_multiplier(features[count_col])
    if availability is not None:
        opta = features["opta_code"]
        points *= availability_multiplier(
            opta.map(availability["status"]),
            opta.map(availability["chance_of_playing_next_round"]),
            horizon,
        )
    return points
