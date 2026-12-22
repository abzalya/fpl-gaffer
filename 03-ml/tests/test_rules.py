import pandas as pd

from evaluation.folds import HOLDOUT_25, SELECTION, holdout_folds
from serving.rules import fixture_multiplier


def test_multiplier_on_series_keeps_index():
    counts = pd.Series([0, 1, 2, 3, 4], index=[5, 6, 7, 8, 9])
    result = fixture_multiplier(counts)
    assert result.tolist() == [0.0, 1.0, 1.8, 2.5, 2.5]
    assert result.index.tolist() == [5, 6, 7, 8, 9]


def test_multiplier_on_scalar():
    assert fixture_multiplier(2) == 1.8


def test_holdout_folds():
    assert holdout_folds({25: 37}) == HOLDOUT_25
    assert holdout_folds({25: 37, 26: 5})[len(HOLDOUT_25):] == [(26, 4), (26, 5)]
    assert holdout_folds({26: 3}) == HOLDOUT_25
    assert not set(SELECTION) & set(HOLDOUT_25)
