import pandas as pd
import pytest

from evaluation.metrics import score_fold, score_predictions, spearman


def test_spearman_with_ties():
    # ranks of pred: 1.5 1.5 3 4; ranks of actual: 1 2 3 4
    assert spearman([1, 1, 2, 3], [1, 2, 3, 4]) == pytest.approx(0.9486833)


def test_spearman_constant_is_zero():
    assert spearman([1, 1, 1], [1, 2, 3]) == 0.0
    assert spearman([1, 2, 3], [0, 0, 0]) == 0.0
    assert spearman([], []) == 0.0


def fold(n=12):
    return pd.DataFrame({
        "season_id": 25, "target_gw": 12,
        "opta_code": range(n, 0, -1),  # highest code first
        "position": 1, "active": True,
        "actual": [float(i) for i in range(n, 0, -1)],  # actual equals opta_code
        "pred": 1.0,
    })


def test_top11_ties_break_by_lowest_opta_code():
    # all predictions tie, so codes 1..11 are picked
    assert score_fold(fold(), "pred")["top11"] == pytest.approx(6.0)


def test_top20_and_counts():
    df = fold(40).assign(pred=lambda d: d["actual"])
    df.loc[df["opta_code"] <= 5, "active"] = False
    result = score_fold(df, "pred")
    assert result["top20"] == 1.0
    assert result["mae"] == 0.0
    assert (result["n"], result["n_active"]) == (40, 35)
    # only one position present: the other three score 0
    assert result["spearman_active"] == pytest.approx(0.25)
    assert result["spearman_active_GKP"] == pytest.approx(1.0)
    assert result["spearman_all"] == pytest.approx(0.25)


def test_mae_and_rmse():
    df = fold(4).assign(pred=lambda d: d["actual"] + [0, 0, 0, 4])
    result = score_fold(df, "pred")
    assert result["mae"] == pytest.approx(1.0)
    assert result["rmse"] == pytest.approx(2.0)


def test_missing_prediction_raises():
    with pytest.raises(ValueError):
        score_fold(fold().assign(pred=float("nan")), "pred")


def test_one_row_per_fold():
    panel = pd.concat([fold(), fold().assign(target_gw=13)])
    assert score_predictions(panel, "pred")["target_gw"].tolist() == [12, 13]
