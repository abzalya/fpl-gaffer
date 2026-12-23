import pandas as pd
import pytest

from evaluation import leaderboard as lb


def scores(spearman, rmse=2.0, folds=10):
    return pd.DataFrame({
        "season_id": 25, "target_gw": range(12, 12 + folds),
        "spearman_active": spearman, "rmse": rmse, "mae": 1.0, "top11": 4.0,
    })


def test_every_listed_model_loads_and_the_proposed_one_is_listed():
    configs, proposed = lb.load_models()
    assert proposed in configs
    assert list(configs["linear"]["model"]["hyperparameters"]) == ["linear"]
    # single models are exactly the parts of the proposed mix
    parts = configs[proposed]["model"]["hyperparameters"]
    for name in ("linear", "xgboost"):
        assert configs[name]["model"]["hyperparameters"][name] == parts[name]


def test_rank_by_spearman_then_rmse():
    tables = {"a": scores(0.4), "b": scores(0.5, 2.1), "c": scores(0.5, 1.9)}
    assert lb.rank(tables) == ["c", "b", "a"]


def test_horizons_are_averaged_per_fold():
    averaged = lb.average_horizons([scores(0.2), scores(0.4), scores(0.6)])
    assert len(averaged) == 10
    assert averaged["spearman_active"].tolist() == pytest.approx([0.4] * 10)


def test_interval_marks_only_what_excludes_zero():
    assert lb.interval(0.2, 0.1, 0.3).endswith("*")
    assert lb.interval(-0.2, -0.3, -0.1).endswith("*")
    assert not lb.interval(0.1, -0.1, 0.3).endswith("*")


def test_expected_points_use_the_gameweek_before_and_the_fixture_count():
    features = pd.DataFrame({
        "opta_code": [1, 2, 3, 1], "gameweek_id": [5, 5, 5, 6], "pts_rolling_3": [2.0, 3.0, 4.0, 99.0],
        "fixture_count_h1": [1, 0, 2, 1], "fixture_count_h2": [1, 1, 1, 1],
    })
    form = lb.expected_points(features, None, [6])[6]
    assert form[1].to_dict() == pytest.approx({1: 2.0, 2: 0.0, 3: 7.2})

    def frame(target, points):  # player 3 has no prediction
        return pd.DataFrame({"target_gw": target, "opta_code": [1, 2], "predicted_points": points})
    model = lb.expected_points(
        features, {1: pd.concat([frame(6, [5.0, 5.0]), frame(7, [9.0, 9.0])]), 2: frame(7, [6.0, 7.0])}, [6])[6]
    assert model[1].to_dict() == pytest.approx({1: 5.0, 2: 0.0, 3: 0.0})
    assert model[2].to_dict() == pytest.approx({1: 6.0, 2: 7.0, 3: 0.0})


def test_weekly_gain_averages_managers_and_subtracts_the_average():
    replays = pd.DataFrame({
        "season_id": 26, "name": "m", "start": [2, 2, 3], "gameweek_id": [2, 3, 3], "points": [60, 50, 70],
    })
    average = pd.DataFrame({"season_id": 26, "gameweek_id": [2, 3], "average": [50, 55]})
    assert lb.weekly_gain(replays, average)["m"].tolist() == [10, 5]
    with pytest.raises(ValueError, match="No average"):
        lb.weekly_gain(replays, average.head(1))


def test_replay_inputs_add_up_double_gameweeks():
    history = pd.DataFrame({
        "season_id": [25, 25, 26], "opta_code": 1, "gameweek_id": 7, "fixture_id": [2, 1, 3],
        "value": [51.0, 50.0, 90.0], "total_points": [3, 6, 9], "minutes": [90, 10, 90],
    })
    features = pd.DataFrame({
        "season_id": [25], "opta_code": 1, "gameweek_id": 7, "element_type": 3, "team_id": 1,
        "pts_rolling_3": 1.0, "fixture_count_h1": 1, "fixture_count_h2": 1,
    })
    rows, prices, results = lb.replay_inputs(features, history, 25)
    assert len(rows) == 1
    assert prices["price"].tolist() == [51]
    assert results.loc[(7, 1)].to_dict() == {"points": 9, "minutes": 100}
