import pandas as pd
import pytest

from evaluation.refit import recipe_hash
from training.recipe import feature_columns, per_match_target, training_rows


def features():
    rows = [(season, gameweek, 1, 1, 2.0) for season in (24, 25) for gameweek in range(1, 11)]
    return pd.DataFrame(rows, columns=["season_id", "gameweek_id", "opta_code",
                                       "fixture_count_h3", "pts_target_h3"])


def test_label_after_v_is_not_used():
    rows = training_rows(features(), 3, season=25, v=8)
    assert rows.loc[rows["season_id"] == 25, "gameweek_id"].max() == 5  # label in gameweek 8
    assert (rows["season_id"] == 24).sum() == 10


def test_later_seasons_are_not_used():
    assert set(training_rows(features(), 3, season=24, v=8)["season_id"]) == {24}


def test_blank_and_unplayed_rows_are_dropped():
    data = features()
    data.loc[0, "fixture_count_h3"] = 0
    data.loc[1, "pts_target_h3"] = None
    assert training_rows(data, 3).index.tolist() == list(range(2, 20))


def test_season_without_v_is_an_error():
    with pytest.raises(ValueError):
        training_rows(features(), 3, season=25)


def test_target_of_a_double_is_per_match():
    rows = pd.DataFrame({"pts_target_h1": [9, 4], "fixture_count_h1": [2, 1]})
    assert per_match_target(rows, 1).tolist() == [4.5, 4.0]


def test_include_list_takes_the_horizon():
    config = {"features": {"include": ["b_h{h}", "a"]}}
    assert feature_columns(config, ["a", "b_h1", "b_h2"], 2) == ["b_h2", "a"]
    with pytest.raises(ValueError, match="b_h3"):
        feature_columns(config, ["a", "b_h1", "b_h2"], 3)


def test_exclude_list_keeps_table_order():
    config = {"features": {"exclude": ["b"]}}
    assert feature_columns(config, ["c", "b", "a"], 1) == ["c", "a"]


def recipe(name="one", depth=10):
    return {"name": name, "algorithm": "random_forest", "feature_cols": ["a"],
            "config_snapshot": {"model": {"hyperparameters": {"max_depth": depth}}}}


def test_recipe_hash_follows_the_definition_not_the_name():
    base = recipe_hash(recipe(), 1)
    assert len(base) == 8
    assert recipe_hash(recipe(name="two"), 1) == base
    assert recipe_hash(recipe(depth=11), 1) != base
    assert recipe_hash(recipe(), 2) != base
