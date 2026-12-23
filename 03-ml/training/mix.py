"""Mix: the plain mean of the per-match models named in the hyperparameters.

  linear       ridge regression on standardised columns, gaps filled with the mean
  xgboost      gradient boosted trees; with a Poisson objective negative points count as 0
  extra_trees  a forest with random split points
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

from training import lean_blend

FOREST_MISSING = -1


class Linear:
    def __init__(self, **hyperparameters):
        # keep_empty_features: a column without any value yet stays in, as 0
        self.model = make_pipeline(
            SimpleImputer(keep_empty_features=True), StandardScaler(), Ridge(**hyperparameters)
        )

    def fit(self, X, y):
        self.model.fit(X, y)
        return self

    def predict(self, X):
        return self.model.predict(X)

    def importances(self):
        """Size of the coefficients on standardised columns."""
        return np.abs(self.model[-1].coef_)


class XGBoost:
    def __init__(self, **hyperparameters):
        self.model = XGBRegressor(**hyperparameters)

    def fit(self, X, y):
        poisson = self.model.get_params()["objective"] == "count:poisson"
        self.model.fit(X, y.clip(min=0) if poisson else y)
        return self

    def predict(self, X):
        return self.model.predict(X).astype(float)

    def importances(self):
        return self.model.feature_importances_


class ExtraTrees:
    def __init__(self, **hyperparameters):
        self.model = ExtraTreesRegressor(**hyperparameters)

    def fit(self, X, y):
        self.model.fit(X.fillna(FOREST_MISSING), y)
        return self

    def predict(self, X):
        return self.model.predict(X.fillna(FOREST_MISSING))

    def importances(self):
        return self.model.feature_importances_


MEMBERS = {"linear": Linear, "xgboost": XGBoost, "extra_trees": ExtraTrees}


class Mix:
    def __init__(self, hyperparameters: dict):
        unknown = sorted(set(hyperparameters) - set(MEMBERS))
        if unknown or not hyperparameters:
            raise ValueError(f"A mix needs members from {', '.join(MEMBERS)}; got {unknown}")
        self.members = {name: MEMBERS[name](**params) for name, params in hyperparameters.items()}

    def fit(self, X: pd.DataFrame, y):
        y = np.asarray(y, dtype=float)
        self.columns = X.columns.tolist()
        for member in self.members.values():
            member.fit(X, y)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.mean([member.predict(X) for member in self.members.values()], axis=0)


# element_type becomes four 0/1 columns: a linear model cannot use a position number.
preprocess = lean_blend.preprocess


def fit(X: pd.DataFrame, y, plays, hyperparameters: dict) -> Mix:
    """plays is not used: playing time is learned from the features."""
    return Mix(hyperparameters).fit(X, y)


def feature_importances(model: Mix, feature_cols: list[str]) -> dict:
    """Mean over members of each member's importances, scaled to sum to 1."""
    shares = [values / values.sum() for values in (m.importances() for m in model.members.values())]
    importances = dict(zip(model.columns, np.mean(shares, axis=0).tolist()))
    return dict(sorted(importances.items(), key=lambda x: x[1], reverse=True))
