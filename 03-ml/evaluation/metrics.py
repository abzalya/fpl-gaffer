"""Fold metrics for point predictions."""

import numpy as np
import pandas as pd

POSITIONS = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}


def spearman(pred, actual) -> float:
    """Spearman correlation with average ranks for ties; 0 if either side is constant."""
    x = pd.Series(np.asarray(pred, dtype=float)).rank()
    y = pd.Series(np.asarray(actual, dtype=float)).rank()
    if x.nunique() < 2 or y.nunique() < 2:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def _top(df: pd.DataFrame, col: str, k: int) -> pd.DataFrame:
    """The k highest rows by col; ties go to the lowest opta_code."""
    return df.sort_values([col, "opta_code"], ascending=[False, True]).head(k)


def score_fold(df: pd.DataFrame, pred_col: str) -> dict:
    if df[pred_col].isna().any():
        raise ValueError(f"Missing values in prediction column {pred_col!r}")

    active = df[df["active"].astype(bool)]
    by_position = {}
    every = []
    for code, name in POSITIONS.items():
        group = active[active["position"] == code]
        by_position[f"spearman_active_{name}"] = spearman(group[pred_col], group["actual"])
        group = df[df["position"] == code]
        every.append(spearman(group[pred_col], group["actual"]))

    picked = _top(df, pred_col, 20)
    best = _top(df, "actual", 20)
    error = df[pred_col].astype(float) - df["actual"]
    return {
        "spearman_active": float(np.mean(list(by_position.values()))),
        **by_position,
        "spearman_all": float(np.mean(every)),
        "top11": float(_top(df, pred_col, 11)["actual"].mean()),
        "top20": float(picked["opta_code"].isin(best["opta_code"]).mean()),
        "mae": float(error.abs().mean()),
        "rmse": float(np.sqrt((error ** 2).mean())),
        "n": len(df),
        "n_active": len(active),
    }


def score_predictions(panel: pd.DataFrame, pred_col: str) -> pd.DataFrame:
    """One row per fold."""
    return pd.DataFrame([
        {"season_id": season, "target_gw": target, **score_fold(fold, pred_col)}
        for (season, target), fold in panel.groupby(["season_id", "target_gw"])
    ])
