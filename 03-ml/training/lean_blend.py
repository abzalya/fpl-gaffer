"""Lean blend: the plain mean of three per-match predictions.

  a. gradient boosting (Poisson loss) on points;
  b. probability of playing times gradient boosting (Poisson) on points of those who play;
  c. a random forest.
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)

from training import random_forest

POSITIONS = (1, 2, 3, 4)
FOREST_MISSING = -1


class LeanBlend:
    def __init__(self, hyperparameters: dict):
        self.points = HistGradientBoostingRegressor(loss="poisson", **hyperparameters["points"])
        self.plays = HistGradientBoostingClassifier(**hyperparameters["plays"])
        self.points_if_plays = HistGradientBoostingRegressor(
            loss="poisson", **hyperparameters["points_if_plays"]
        )
        self.forest = RandomForestRegressor(**hyperparameters["forest"])

    def fit(self, X: pd.DataFrame, y, plays):
        y = np.asarray(y, dtype=float)
        plays = np.asarray(plays, dtype=bool)
        clipped = y.clip(min=0)  # the Poisson loss takes no negative values
        self.points.fit(X, clipped)
        self.plays.fit(X, plays)
        self.points_if_plays.fit(X[plays], clipped[plays])
        self.forest.fit(X.fillna(FOREST_MISSING), y)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        two_part = self.plays.predict_proba(X)[:, 1] * self.points_if_plays.predict(X)
        forest = self.forest.predict(X.fillna(FOREST_MISSING))
        return (self.points.predict(X) + two_part + forest) / 3


def preprocess(X: pd.DataFrame, categorical_str_cols: list[str]) -> pd.DataFrame:
    """random_forest.preprocess, then element_type as four 0/1 columns."""
    X = random_forest.preprocess(X, categorical_str_cols)
    if "element_type" not in X.columns:
        return X
    position = X.pop("element_type")
    unknown = position[~position.isin(POSITIONS)]
    if not unknown.empty:
        raise ValueError(f"element_type must be 1 to 4, got {sorted(set(unknown.astype(str)))}")
    for code in POSITIONS:
        X[f"element_type_{code}"] = (position == code).astype(int)
    return X


def fit(X: pd.DataFrame, y, plays, hyperparameters: dict) -> LeanBlend:
    return LeanBlend(hyperparameters).fit(X, y, plays)


def feature_importances(model: LeanBlend, feature_cols: list[str]) -> dict:
    """The forest's importances, by model input column (element_type appears as four)."""
    forest = model.forest
    importances = dict(zip(forest.feature_names_in_.tolist(), forest.feature_importances_.tolist()))
    return dict(sorted(importances.items(), key=lambda x: x[1], reverse=True))
