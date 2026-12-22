from contextlib import nullcontext
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import predict


class Constant:
    def predict(self, X):
        return np.full(len(X), 2.0)


@pytest.fixture
def written(monkeypatch):
    """predict.py with every database and file access replaced; collects written rows."""
    features = pd.DataFrame({"opta_code": [1, 2], "pts": [1.0, 2.0],
                             **{f"fixture_count_h{h}": [1, 1] for h in (1, 2, 3)}})
    availability = pd.DataFrame(
        {"status": ["a", "a"], "chance_of_playing_next_round": [None, None]}, index=[1, 2])
    written = []

    monkeypatch.setattr(predict, "engine", SimpleNamespace(begin=lambda: nullcontext()))
    monkeypatch.setattr(predict, "_production_horizons", lambda: [1, 2, 3])
    monkeypatch.setattr(predict, "load_latest_features", lambda: (features, 26, 16))
    monkeypatch.setattr(predict, "load_last_gameweek", lambda season: 38)
    monkeypatch.setattr(predict, "load_availability", lambda season: availability)
    monkeypatch.setattr(predict, "load_player_names", lambda season: pd.Series({1: "A", 2: "B"}))
    monkeypatch.setattr(predict, "load_deadline", lambda season, gw: None)
    monkeypatch.setattr(predict, "_load_production_artefact", lambda h: {
        "run_id": "00000000-0000-0000-0000-000000000001", "algorithm": "random_forest",
        "artefact_path": f"h{h}.pkl", "feature_cols": ["pts"],
        "config_snapshot": {"features": {}}})
    monkeypatch.setattr(predict, "resolve_artefact",
                        lambda path: SimpleNamespace(name=path))
    monkeypatch.setattr(predict.joblib, "load", lambda path: Constant())
    monkeypatch.setattr(predict, "save_predictions",
                        lambda conn, rows: written.append(rows) or len(rows))
    return written


def test_writes_all_horizons_at_once(written):
    assert predict.main([]) == 0
    assert len(written) == 1
    assert written[0]["predicted_gameweek_id"].tolist() == [17, 17, 18, 18, 19, 19]
    assert set(written[0]["features_gameweek_id"]) == {16}


def test_nothing_written_when_second_horizon_fails(written, monkeypatch, capsys):
    def resolve(path):
        if path == "h2.pkl":
            raise FileNotFoundError("Model file h2.pkl is missing")
        return SimpleNamespace(name=path)

    monkeypatch.setattr(predict, "resolve_artefact", resolve)
    assert predict.main([]) == 1
    assert written == []
    assert capsys.readouterr().err == "Error: Model file h2.pkl is missing\n"


def test_dry_run_writes_nothing(written):
    assert predict.main(["--dry-run"]) == 0
    assert written == []


def test_season_end_skips_horizons(written, monkeypatch, capsys):
    monkeypatch.setattr(predict, "load_last_gameweek", lambda season: 17)
    assert predict.main([]) == 0
    assert set(written[0]["horizon"]) == {1}
    assert "h2: skipped" in capsys.readouterr().out


def test_season_over_exits_zero(written, monkeypatch, capsys):
    monkeypatch.setattr(predict, "load_last_gameweek", lambda season: 16)
    assert predict.main([]) == 0
    assert written == []
    assert "Nothing to predict" in capsys.readouterr().out
