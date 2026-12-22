"""Promotion rules: per-fold score tables in, a decision out. No database access.

A score table is the output of evaluation.metrics.score_predictions, with the fixture
rule already applied to the predictions. Deltas are candidate minus incumbent. The
thresholds were fixed before any candidate was scored; do not tune them.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np

from evaluation.compare import FOLD_KEYS, MIN_COMMON_FOLDS, paired

PRIMARY = "spearman_active"
COMPARED = [PRIMARY, "mae", "top11"]
MEANS = [PRIMARY, "spearman_all", "mae", "top11"]

# Alarm: scores this good mean the model probably sees the future.
ALARM_SPEARMAN_ALL_H1 = 0.85
ALARM_MAE = 0.7
# Refresh: how much worse than the incumbent the interval may reach.
REFRESH_PRIMARY_MARGIN = -0.02
REFRESH_MAE_MARGIN = 0.02


@dataclass(frozen=True)
class Rule:
    name: str
    passed: bool
    text: str


@dataclass
class GateResult:
    kind: str                  # new_recipe, refresh or first
    horizon: int
    rules: list
    folds: dict = field(default_factory=dict)    # fold set -> [[season, target gameweek]]
    means: dict = field(default_factory=dict)    # fold set -> side -> metric
    deltas: dict = field(default_factory=dict)   # fold set -> metric -> mean, low, high
    date: str = field(default_factory=lambda: datetime.now(timezone.utc).date().isoformat())

    @property
    def passed(self) -> bool:
        return bool(self.rules) and all(rule.passed for rule in self.rules)

    @property
    def lines(self) -> list[str]:
        return [f"  {'pass' if r.passed else 'FAIL'}  {r.name}: {r.text}" for r in self.rules]

    def summary(self) -> dict:
        """JSON-serialisable record of the decision."""
        return {
            "kind": self.kind,
            "horizon": self.horizon,
            "passed": self.passed,
            "date": self.date,
            "folds": self.folds,
            "means": self.means,
            "deltas": self.deltas,
            "rules": [{"name": r.name, "passed": r.passed, "text": r.text} for r in self.rules],
        }


def artefact_rule(n_players: int, error: str | None = None) -> Rule:
    """The stored candidate file loads and predicts every current player."""
    if error is None:
        return Rule("model file", True, f"loads, finite predictions for {n_players} current players")
    return Rule("model file", False, f"{error} ({n_players} current players)")


def _folds(table) -> list:
    return sorted([int(s), int(t)] for s, t in zip(table["season_id"], table["target_gw"]))


def _means(table) -> dict:
    return {metric: float(table[metric].mean()) for metric in MEANS}


def _record(result: GateResult, label: str, candidate, incumbent=None):
    """Folds and means of one fold set and, against an incumbent, the paired deltas."""
    result.folds[label] = _folds(candidate)
    result.means[label] = {"candidate": _means(candidate)}
    if incumbent is None:
        return
    if _folds(incumbent) != result.folds[label]:
        raise ValueError(f"Candidate and incumbent were scored on different {label} folds")
    result.means[label]["incumbent"] = _means(incumbent)

    if len(candidate) >= MIN_COMMON_FOLDS:
        compared = paired(candidate, incumbent, COMPARED)
        result.deltas[label] = {
            m: {k: compared[m][k] for k in ("mean", "low", "high")} for m in COMPARED
        }
    else:  # too few folds for an interval: the mean only
        joined = candidate.merge(incumbent, on=FOLD_KEYS, suffixes=("_cand", "_base"))
        result.deltas[label] = {
            m: {"mean": float((joined[f"{m}_cand"] - joined[f"{m}_base"]).mean())}
            for m in COMPARED
        }


def _alarm(tables: list, horizon: int) -> Rule:
    """Candidate means over every fold it was scored on."""
    folds = sum(len(t) for t in tables)
    if not folds:
        return Rule("alarm", True, "not checked, no folds scored")
    spearman = float(np.concatenate([t["spearman_all"].to_numpy() for t in tables]).mean())
    mae = float(np.concatenate([t["mae"].to_numpy() for t in tables]).mean())

    passed = bool(np.isfinite(spearman) and np.isfinite(mae) and mae >= ALARM_MAE)
    limit = "no limit at this horizon"
    if horizon == 1:
        passed = passed and spearman <= ALARM_SPEARMAN_ALL_H1
        limit = f"at most {ALARM_SPEARMAN_ALL_H1}"
    return Rule("alarm", passed,
                f"candidate spearman_all {spearman:.4f} ({limit}), "
                f"mae {mae:.4f} (at least {ALARM_MAE}), {folds} folds")


def _interval(delta: dict) -> str:
    return f"delta {delta['mean']:+.4f} [{delta['low']:+.4f}, {delta['high']:+.4f}]"


def new_recipe(selection_candidate, selection_incumbent, holdout_candidate, holdout_incumbent,
               horizon: int) -> GateResult:
    """Rule B: both recipes refitted for each fold."""
    result = GateResult("new_recipe", horizon, [])
    _record(result, "selection", selection_candidate, selection_incumbent)
    _record(result, "holdout", holdout_candidate, holdout_incumbent)
    selection, holdout = result.deltas["selection"], result.deltas["holdout"]
    n, n_holdout = len(selection_candidate), len(holdout_candidate)

    primary, mae, top11 = (selection[m] for m in COMPARED)
    holdout_mean = holdout[PRIMARY]["mean"]
    result.rules = [
        _alarm([selection_candidate, holdout_candidate], horizon),
        Rule(f"selection {PRIMARY}", primary["low"] > 0,
             f"{_interval(primary)}, lower bound must be > 0, {n} folds"),
        Rule(f"holdout {PRIMARY}", holdout_mean > 0,
             f"mean delta {holdout_mean:+.4f}, must be > 0, {n_holdout} folds"),
        Rule("selection mae", mae["low"] <= 0,
             f"{_interval(mae)}, lower bound must be <= 0, {n} folds"),
        Rule("selection top11", top11["high"] >= 0,
             f"{_interval(top11)}, upper bound must be >= 0, {n} folds"),
    ]
    return result


def too_few_folds(n: int, horizon: int) -> GateResult:
    """Rule C without enough gameweeks to judge: nothing needs to be scored."""
    return GateResult("refresh", horizon, [_alarm([], horizon), _fold_count(n)])


def _fold_count(n: int) -> Rule:
    if n >= MIN_COMMON_FOLDS:
        return Rule("folds", True, f"{n} gameweeks completed since the production model was "
                                   f"trained, {MIN_COMMON_FOLDS} needed")
    return Rule("folds", False, f"only {n} gameweeks completed since the production model was "
                                f"trained, {MIN_COMMON_FOLDS} needed")


def refresh(candidate, incumbent, horizon: int) -> GateResult:
    """Rule C: the same recipe on newer data, on gameweeks the incumbent cannot have seen."""
    n = len(candidate)
    result = GateResult("refresh", horizon, [_alarm([candidate], horizon), _fold_count(n)])
    if n < MIN_COMMON_FOLDS:
        return result

    _record(result, "since_incumbent", candidate, incumbent)
    deltas = result.deltas["since_incumbent"]
    primary, mae = deltas[PRIMARY], deltas["mae"]
    result.rules += [
        Rule(PRIMARY, primary["low"] > REFRESH_PRIMARY_MARGIN,
             f"{_interval(primary)}, lower bound must be > {REFRESH_PRIMARY_MARGIN:+}, {n} folds"),
        Rule("mae", mae["high"] < REFRESH_MAE_MARGIN,
             f"{_interval(mae)}, upper bound must be < {REFRESH_MAE_MARGIN:+}, {n} folds"),
    ]
    return result


def first(candidate, horizon: int) -> GateResult:
    """Rule D: no production model yet, so only the alarm on the selection folds."""
    result = GateResult("first", horizon, [
        _alarm([candidate], horizon),
        Rule("incumbent", True, "no production model for this horizon, nothing to compare with"),
    ])
    _record(result, "selection", candidate)
    return result
