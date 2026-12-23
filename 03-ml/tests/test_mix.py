import copy
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from serving.model import predict_per_match
from tests.test_lean_blend import COLS, rows
from training import mix
from training.recipe import fit_model

CONFIG = yaml.safe_load((Path(__file__).parents[1] / "config_linear_xgboost.yaml").read_text())


def fitted(*members, data=None):
    config = copy.deepcopy(CONFIG)
    params = config["model"]["hyperparameters"]
    params["extra_trees"] = {"n_estimators": 10, "random_state": 0}
    config["model"]["hyperparameters"] = {name: params[name] for name in members}
    data = rows() if data is None else data
    model = fit_model(config, COLS, data, 1)
    return model, predict_per_match(model, "mix", COLS, config, data)


def test_the_mix_is_the_mean_of_its_members():
    parts = [fitted(name)[1] for name in ("linear", "xgboost", "extra_trees")]
    _, mixed = fitted("linear", "xgboost", "extra_trees")
    np.testing.assert_allclose(mixed, np.mean(parts, axis=0))


def test_gaps_and_an_empty_column_are_handled():
    _, predicted = fitted("linear", "xgboost", "extra_trees", data=rows().assign(now_cost=np.nan))
    assert np.isfinite(predicted).all()


def test_predictions_survive_pickling():
    model, predicted = fitted("linear", "xgboost")
    data = rows()
    again = predict_per_match(pickle.loads(pickle.dumps(model)), "mix", COLS, CONFIG, data)
    pd.testing.assert_series_equal(again, predicted)


def test_importances_cover_the_inputs_and_sum_to_one():
    model, _ = fitted("linear", "xgboost")
    importances = mix.feature_importances(model, COLS)
    assert set(importances) == {"minutes", "now_cost", *(f"element_type_{c}" for c in (1, 2, 3, 4))}
    assert sum(importances.values()) == pytest.approx(1)


@pytest.mark.parametrize("hyperparameters", [{}, {"neural_net": {}}])
def test_unknown_or_missing_members_are_rejected(hyperparameters):
    with pytest.raises(ValueError, match="members"):
        mix.Mix(hyperparameters)
