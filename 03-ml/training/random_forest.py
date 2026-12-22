# Random Forest training module.
# Version: 2.0.0

import pandas as pd
from sklearn.ensemble import RandomForestRegressor

# Maps the 'status' string column (a/d/i/s/u) to integers.
# Unknown values (e.g. NaN, unexpected strings) become -1.
STATUS_MAP = {"a": 0, "d": 1, "i": 2, "s": 3, "u": 4}


def preprocess(X: pd.DataFrame, categorical_str_cols: list[str]):
    X = X.copy()

    # String → int
    for col in categorical_str_cols:
        if col in X.columns:
            X[col] = X[col].map(STATUS_MAP).fillna(-1).astype(int)

    # Boolean → int
    bool_cols = X.select_dtypes(include="bool").columns.tolist()
    for col in bool_cols:
        X[col] = X[col].astype(int)
    return X


def _build_model(hyperparams: dict):
    return RandomForestRegressor(**hyperparams)


def fit(X: pd.DataFrame, y, plays, hyperparameters: dict):
    """plays is not used: the forest learns playing time from the features."""
    return _build_model(hyperparameters).fit(X, y)


def feature_importances(model: RandomForestRegressor, feature_cols: list[str]):
    importances = dict(zip(feature_cols, model.feature_importances_.tolist()))
    return dict(sorted(importances.items(), key=lambda x: x[1], reverse=True))
