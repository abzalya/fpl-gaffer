import pandas as pd
import pytest

from evaluation.compare import bootstrap_ci, paired


def folds(values):
    return pd.DataFrame({
        "season_id": 25, "target_gw": range(12, 12 + len(values)), "top11": values
    })


def test_bootstrap_is_deterministic():
    deltas = [0.1, -0.2, 0.4, 0.3, 0.0, 0.2, 0.5, -0.1]
    mean, low, high = bootstrap_ci(deltas)
    assert (mean, low, high) == bootstrap_ci(deltas)
    assert low < mean < high


def test_bootstrap_constant():
    assert bootstrap_ci([1.0] * 10) == (1.0, 1.0, 1.0)


def test_paired_joins_on_fold():
    base = folds([float(i) for i in range(10)])
    candidate = folds([float(i) + 1 for i in range(10)]).iloc[::-1]
    result = paired(candidate, base, ["top11"])["top11"]
    assert (result["mean"], result["low"], result["high"]) == (1.0, 1.0, 1.0)
    assert result["deltas"]["delta"].tolist() == [1.0] * 10


def test_paired_needs_eight_common_folds():
    with pytest.raises(ValueError):
        paired(folds([1.0] * 7), folds([1.0] * 12), ["top11"])
