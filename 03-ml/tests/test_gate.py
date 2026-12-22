import json

import numpy as np
import pandas as pd
import pytest

from evaluation import gate

BASE = {"spearman_active": 0.30, "spearman_all": 0.50, "mae": 1.05, "top11": 4.0}


def table(n=20, seed=0, noise=0.0, **shift):
    """n folds around BASE; shift moves a metric, noise makes the paired deltas vary.

    noise is one size for every metric, or {metric: size}; it leaves the means alone.
    """
    rng = np.random.default_rng(1)
    jitter = np.random.default_rng(seed + 100).normal(0, 1, n)
    frame = pd.DataFrame({"season_id": 25, "target_gw": np.arange(12, 12 + n)})
    for metric, value in BASE.items():
        frame[metric] = (value + rng.normal(0, 0.01, n) + shift.get(metric, 0.0)
                         + (noise.get(metric, 0.0) if isinstance(noise, dict) else noise)
                         * (jitter - jitter.mean()))
    return frame


def failed(result):
    return [rule.name for rule in result.rules if not rule.passed]


def recipe(selection, holdout=None, horizon=1):
    holdout = selection if holdout is None else holdout
    return gate.new_recipe(selection, table(), holdout, table(), horizon)


@pytest.mark.parametrize("shift, passed", [(-0.05, False), (0.0, False), (0.05, True)])
def test_new_recipe_must_be_clearly_better(shift, passed):
    result = recipe(table(spearman_active=shift))
    assert result.passed is passed
    assert failed(result) == ([] if passed else ["selection spearman_active",
                                                 "holdout spearman_active"])
    assert [rule.name for rule in result.rules] == [
        "alarm", "selection spearman_active", "holdout spearman_active",
        "selection mae", "selection top11"]
    assert len(result.lines) == 5
    json.dumps(result.summary(), allow_nan=False)


def test_new_recipe_needs_a_positive_holdout():
    result = recipe(table(spearman_active=0.05), table(spearman_active=-0.01))
    assert failed(result) == ["holdout spearman_active"]


def test_new_recipe_mean_gain_inside_the_noise_is_refused():
    result = recipe(table(spearman_active=0.01, noise={"spearman_active": 0.05}),
                    table(spearman_active=0.05))
    delta = result.deltas["selection"]["spearman_active"]
    assert delta["low"] < 0 < delta["mean"] < delta["high"]
    assert result.deltas["holdout"]["spearman_active"]["mean"] > 0.04
    assert failed(result) == ["selection spearman_active"]


def test_new_recipe_guardrails_pass_when_worse_only_on_average():
    noisy = table(spearman_active=0.05, mae=0.01, top11=-0.01,
                  noise={"mae": 0.05, "top11": 0.05})
    result = recipe(noisy, table(spearman_active=0.05))
    mae, top11 = (result.deltas["selection"][m] for m in ("mae", "top11"))
    assert mae["low"] <= 0 < mae["mean"]
    assert top11["mean"] < 0 <= top11["high"]
    assert result.passed, result.lines


@pytest.mark.parametrize("mean, passed", [(0.01, True), (-0.01, False)])
def test_new_recipe_holdout_is_judged_on_its_mean(mean, passed):
    result = recipe(table(spearman_active=0.05),
                    table(spearman_active=mean, noise={"spearman_active": 0.05}))
    delta = result.deltas["holdout"]["spearman_active"]
    assert delta["low"] < 0 < delta["high"]
    assert delta["mean"] == pytest.approx(mean)
    assert failed(result) == ([] if passed else ["holdout spearman_active"])


def test_new_recipe_holdout_may_have_too_few_folds_for_an_interval():
    result = gate.new_recipe(table(spearman_active=0.05), table(),
                             table(6, spearman_active=0.05), table(6), 1)
    assert result.passed
    assert set(result.deltas["holdout"]["spearman_active"]) == {"mean"}


@pytest.mark.parametrize("shift, rule", [({"mae": 0.1}, "selection mae"),
                                         ({"top11": -0.5}, "selection top11")])
def test_new_recipe_guardrails(shift, rule):
    assert failed(recipe(table(spearman_active=0.05, **shift))) == [rule]


@pytest.mark.parametrize("shift, horizon, passed", [
    ({"spearman_all": 0.4}, 1, False),   # 0.90
    ({"spearman_all": 0.4}, 2, True),    # the spearman limit is for h1 only
    ({"mae": -0.4}, 3, False),           # 0.65
])
def test_alarm(shift, horizon, passed):
    result = gate.first(table(**shift), horizon)
    assert result.rules[0].name == "alarm"
    assert result.passed is passed


def test_first_model():
    result = gate.first(table(), 1)
    assert result.passed and result.kind == "first"
    assert result.summary()["folds"]["selection"][0] == [25, 12]
    assert "incumbent" not in result.summary()["means"]["selection"]


def test_refresh_equal_is_promoted():
    result = gate.refresh(table(13), table(13), 1)
    assert result.passed and result.kind == "refresh"
    assert [rule.name for rule in result.rules] == ["alarm", "folds", "spearman_active", "mae"]


@pytest.mark.parametrize("shift, rule", [({"spearman_active": -0.03}, "spearman_active"),
                                         ({"mae": 0.03}, "mae")])
def test_refresh_worse_than_the_margin_is_refused(shift, rule):
    assert failed(gate.refresh(table(13, noise=0.002, **shift), table(13), 1)) == [rule]


def test_refresh_slightly_worse_within_the_margin_is_promoted():
    assert gate.refresh(table(13, spearman_active=-0.01, mae=0.01), table(13), 1).passed


def test_refresh_primary_is_judged_on_the_lower_bound():
    result = gate.refresh(table(13, spearman_active=-0.01, noise={"spearman_active": 0.05}),
                          table(13), 1)
    delta = result.deltas["since_incumbent"]["spearman_active"]
    assert delta["low"] < -0.02 < delta["mean"]
    assert failed(result) == ["spearman_active"]


def test_refresh_mae_is_judged_on_the_upper_bound():
    result = gate.refresh(table(13, mae=0.01, noise={"mae": 0.05}), table(13), 1)
    delta = result.deltas["since_incumbent"]["mae"]
    assert delta["mean"] < 0.02 < delta["high"]
    assert failed(result) == ["mae"]


def test_refresh_with_seven_folds_is_refused():
    for result in (gate.refresh(table(7), table(7), 1), gate.too_few_folds(7, 1)):
        assert failed(result) == ["folds"]
        assert result.rules[1].text == (
            "only 7 gameweeks completed since the production model was trained, 8 needed")
        json.dumps(result.summary(), allow_nan=False)


def test_different_folds_are_an_error():
    with pytest.raises(ValueError, match="different"):
        gate.refresh(table(13), table(12), 1)


def test_artefact_rule_decides_too():
    result = gate.first(table(), 1)
    result.rules.append(gate.artefact_rule(800, "3 predictions are not finite"))
    assert not result.passed
