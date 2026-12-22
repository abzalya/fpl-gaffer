import pickle
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from serving.model import predict_per_match
from training.recipe import fit_model

CONFIG = yaml.safe_load((Path(__file__).parents[1] / "config_lean_blend.yaml").read_text())
COLS = ["minutes", "element_type", "now_cost"]


def rows(n=400):
    rng = np.random.default_rng(0)
    minutes = rng.choice([0, 90], n).astype(float)
    data = pd.DataFrame({
        "minutes": minutes,
        "element_type": rng.integers(1, 4, n),  # no forward
        "now_cost": rng.integers(40, 130, n).astype(float),
        "fixture_count_h1": rng.choice([1, 2], n),
        "pts_target_h1": np.where(minutes > 0, rng.integers(-2, 12, n), 0),
        "minutes_target_h1": minutes,
    })
    data.loc[::7, "now_cost"] = np.nan
    data.loc[::11, "minutes"] = np.nan
    return data


@pytest.fixture(scope="module")
def model():
    return fit_model(CONFIG, COLS, rows(), 1)


def predict(model, data):
    return predict_per_match(model, "lean_blend", COLS, CONFIG, data)


def test_predictions_are_finite_and_survive_pickling(model):
    data = rows()
    result = predict(model, data)
    assert np.isfinite(result).all()
    pd.testing.assert_series_equal(predict(pickle.loads(pickle.dumps(model)), data), result)


def test_four_position_columns_even_if_one_is_absent(model):
    names = model.forest.feature_names_in_.tolist()
    assert [f"element_type_{code}" for code in (1, 2, 3, 4)] == names[-4:]
    assert "element_type" not in names
    assert np.isfinite(predict(model, rows(5).assign(element_type=4))).all()


@pytest.mark.parametrize("position", [0, 5, np.nan])
def test_unknown_position_is_rejected(model, position):
    with pytest.raises(ValueError, match="element_type"):
        predict(model, rows(5).assign(element_type=position))
