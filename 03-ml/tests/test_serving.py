import numpy as np
import pandas as pd
import pytest

from registry import logger
from serving.model import ServingError, predict_points
from serving.rules import availability_multiplier

CONFIG = {"features": {"categorical_str": ["status"]}}
COLS = ["fixture_is_home_h2", "status", "pts"]


class Constant:
    def predict(self, X):
        self.seen = X
        return np.full(len(X), 2.0)


def frame(counts, **extra):
    n = len(counts)
    return pd.DataFrame({
        "opta_code": range(1, n + 1),
        "pts": [1.0] * n,
        "status": ["a"] * n,
        "fixture_is_home_h2": np.array(([True, None, False] * n)[:n], dtype=object),
        "fixture_count_h1": counts,
        "fixture_count_h2": counts,
        **extra,
    }, index=range(10, 10 + n))


def predict(features, model=None, horizon=1, availability=None, cols=COLS):
    return predict_points(model or Constant(), "random_forest", cols, CONFIG, features,
                          horizon, availability)


def test_availability_multiplier():
    status = pd.Series(["a", "d", "u", "n", "i"], index=[3, 4, 5, 6, 7])
    chance = pd.Series([None, 75, 100, None, 0], index=status.index, dtype=object)
    assert availability_multiplier(status, chance, 1).tolist() == [1.0, 0.75, 0.0, 0.0, 0.0]
    for horizon in (2, 3):
        result = availability_multiplier(status, chance, horizon)
        assert result.tolist() == [1.0, 1.0, 0.0, 0.0, 1.0]
        assert result.index.tolist() == [3, 4, 5, 6, 7]


def test_blank_and_double():
    result = predict(frame([0, 1, 2]))
    assert result.tolist() == pytest.approx([0.0, 2.0, 3.6])
    assert result.index.tolist() == [10, 11, 12]


def test_availability_is_matched_by_opta_code():
    availability = pd.DataFrame(
        {"status": ["a", "u"], "chance_of_playing_next_round": [50, None]}, index=[2, 1])
    features = frame([1, 1, 1])
    assert predict(features, availability=availability).tolist() == [0.0, 1.0, 2.0]
    assert predict(features, horizon=2, availability=availability).tolist() == [0.0, 2.0, 2.0]


def test_columns_are_passed_in_stored_order_as_numbers():
    model = Constant()
    predict(frame([1, 1, 1]), model)
    assert model.seen.columns.tolist() == COLS
    assert model.seen["fixture_is_home_h2"].dtype == float
    np.testing.assert_array_equal(model.seen["fixture_is_home_h2"], [1.0, np.nan, 0.0])


def test_all_null_column_becomes_nan():
    model = Constant()
    features = frame([1, 1, 1], fixture_is_home_h2=pd.Series([None] * 3, index=[10, 11, 12],
                                                             dtype=object))
    predict(features, model)
    assert model.seen["fixture_is_home_h2"].isna().all()


def test_missing_columns_are_listed():
    with pytest.raises(ServingError, match="gone_a, gone_b"):
        predict(frame([1]), cols=[*COLS, "gone_a", "gone_b"])


def test_null_fixture_count_is_an_error():
    with pytest.raises(ServingError, match="fixture_count_h1"):
        predict(frame([1, None]))


@pytest.mark.parametrize("stored", [
    "/Users/x/old folder/03-ml/artefacts/m.pkl",
    "C:\\old\\artefacts\\m.pkl",
    "m.pkl",
])
def test_resolve_artefact(stored, tmp_path, monkeypatch):
    monkeypatch.setattr(logger, "ARTEFACTS_DIR", tmp_path)
    (tmp_path / "m.pkl").write_bytes(b"")
    assert logger.resolve_artefact(stored) == tmp_path / "m.pkl"


def test_resolve_artefact_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(logger, "ARTEFACTS_DIR", tmp_path)
    with pytest.raises(FileNotFoundError, match="nope.pkl"):
        logger.resolve_artefact("/somewhere/nope.pkl")
