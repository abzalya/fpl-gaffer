"""Paired comparison of per-fold metrics with bootstrap intervals."""

import numpy as np
import pandas as pd

MIN_COMMON_FOLDS = 8
FOLD_KEYS = ["season_id", "target_gw"]


def bootstrap_ci(deltas, n: int = 4000, seed: int = 0) -> tuple[float, float, float]:
    """(mean, low, high): percentile 95% interval, resampling folds."""
    d = np.asarray(deltas, dtype=float)
    rng = np.random.default_rng(seed)
    means = rng.choice(d, (n, len(d))).mean(1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(d.mean()), float(low), float(high)


def paired(candidate_folds: pd.DataFrame, baseline_folds: pd.DataFrame, metrics) -> dict:
    """Candidate minus baseline, per metric, over the folds both have."""
    joined = candidate_folds.merge(
        baseline_folds, on=FOLD_KEYS, suffixes=("_cand", "_base"), validate="one_to_one"
    ).sort_values(FOLD_KEYS)
    if len(joined) < MIN_COMMON_FOLDS:
        raise ValueError(
            f"Need at least {MIN_COMMON_FOLDS} common folds, got {len(joined)}"
        )
    result = {}
    for metric in metrics:
        deltas = joined[f"{metric}_cand"] - joined[f"{metric}_base"]
        mean, low, high = bootstrap_ci(deltas)
        per_fold = joined[FOLD_KEYS].assign(delta=deltas).reset_index(drop=True)
        result[metric] = {"mean": mean, "low": low, "high": high, "deltas": per_fold}
    return result
