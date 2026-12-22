import uuid
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import promote
from registry import logger

PRODUCTION = "e9866981-a3b3-415e-9345-fa76f44f621f"
CANDIDATE = "ea106695-8161-464d-92c3-51f6a9b5b2f8"
TWIN = "ea106695-0000-0000-0000-000000000000"
TRAINED = datetime(2026, 5, 21, tzinfo=timezone.utc)


def row(run_id, horizon, ident, production=False, promoted=False, trees=300, **extra):
    return {
        "id": ident, "run_id": uuid.UUID(run_id), "run_at": TRAINED, "horizon": horizon,
        "algorithm": "random_forest", "artefact_path": f"{run_id[:8]}_h{horizon}.pkl",
        "feature_cols": ["pts"],
        "config_snapshot": {"features": {}, "model": {"hyperparameters": {"n_estimators": trees}}},
        "is_production": production, "promoted_at": TRAINED if promoted or production else None,
        "gate": None, **extra,
    }


def registry():
    return [
        *[row(PRODUCTION, h, h, production=True) for h in (1, 2)],
        *[row(CANDIDATE, h, 10 + h, trees=100) for h in (1, 2)],
    ]


def scores(folds, shift=0.0):
    return pd.DataFrame({
        "season_id": [s for s, _ in folds], "target_gw": [t for _, t in folds],
        "spearman_active": 0.3 + shift, "spearman_all": 0.5, "mae": 1.05, "top11": 4.0,
    })


@pytest.fixture
def world(monkeypatch):
    """promote.py with the registry, the database and every score replaced."""
    world = SimpleNamespace(rows=registry(), promoted={}, recorded={}, scored=[])

    def refitted(candidate, horizon, folds):
        world.scored.append((horizon, len(folds)))
        better = str(candidate["run_id"]) == CANDIDATE and horizon == 1
        worse = str(candidate["run_id"]) == CANDIDATE and horizon != 1
        return scores(folds, 0.05 if better else -0.05 if worse else 0.0)

    monkeypatch.setattr(promote, "engine", SimpleNamespace(begin=lambda: nullcontext()))
    monkeypatch.setattr(promote, "load_registry", lambda: world.rows)
    monkeypatch.setattr(promote, "load_latest_features",
                        lambda: (pd.DataFrame({"opta_code": [1, 2]}), 26, 16))
    monkeypatch.setattr(promote, "load_completed", lambda engine: {25: 37, 26: 16})
    monkeypatch.setattr(promote, "check_artefact", lambda candidate, features: None)
    monkeypatch.setattr(promote, "score_refitted", refitted)
    monkeypatch.setattr(promote, "resolve_artefact", lambda path: path)
    monkeypatch.setattr(promote, "promote",
                        lambda conn, ident, h, record: world.promoted.__setitem__(ident, record))
    monkeypatch.setattr(promote, "record_gate",
                        lambda conn, ident, record: world.recorded.__setitem__(ident, record))
    return world


def test_only_the_passing_horizon_is_promoted(world, capsys):
    assert promote.main(["--run-id", "ea106695"]) == 3
    assert list(world.promoted) == [11] and list(world.recorded) == [12]
    assert world.promoted[11]["passed"] and not world.recorded[12]["passed"]
    assert world.recorded[12]["kind"] == "new_recipe"
    assert world.recorded[12]["incumbent_run_id"] == PRODUCTION
    out = capsys.readouterr().out
    assert "h1: promoted" in out and "h2: refused" in out
    assert "FAIL  selection spearman_active" in out


def test_one_passing_horizon_exits_zero(world):
    assert promote.main(["--run-id", CANDIDATE, "--horizon", "1"]) == 0
    assert list(world.promoted) == [11] and world.recorded == {}


def test_dry_run_changes_nothing(world, capsys):
    assert promote.main(["--run-id", "ea106695", "--dry-run"]) == 3
    assert world.promoted == {} and world.recorded == {}
    assert "would be promoted" in capsys.readouterr().out


def test_production_candidate_is_refused_without_scoring(world, capsys):
    assert promote.main(["--run-id", "e9866981"]) == 3
    assert world.scored == [] and world.promoted == {} and world.recorded == {}
    assert "already production" in capsys.readouterr().out


def test_unloadable_candidate_is_refused_without_scoring(world, monkeypatch):
    monkeypatch.setattr(promote, "check_artefact", lambda candidate, features: "broken")
    assert promote.main(["--run-id", "ea106695"]) == 3
    assert world.scored == [] and world.promoted == {} and set(world.recorded) == {11, 12}


def test_too_few_new_gameweeks_scores_nothing(world, monkeypatch, capsys):
    world.rows = [row(PRODUCTION, 1, 1, production=True), row(CANDIDATE, 1, 11)]
    later = TRAINED + timedelta(days=1)
    monkeypatch.setattr(promote, "load_completed", lambda engine: {25: 37, 26: 10})
    monkeypatch.setattr(promote, "load_deadlines", lambda: {
        **{(25, gw): TRAINED - timedelta(days=1) for gw in range(32, 38)},
        **{(26, gw): later for gw in range(4, 11)}})
    assert promote.main(["--run-id", "ea106695"]) == 3
    assert world.scored == []
    assert "only 7 gameweeks completed" in capsys.readouterr().out


@pytest.mark.parametrize("run_id, message", [
    ("ea10669", "too short"), ("ffffffff", "Unknown run id"), ("ea106695", "ambiguous")])
def test_bad_run_id(world, capsys, run_id, message):
    world.rows.append(row(TWIN, 1, 20))
    assert promote.main(["--run-id", run_id]) == 1
    err = capsys.readouterr().err
    assert message in err and err.count("\n") == 1
    assert world.promoted == {} and world.recorded == {}


def test_unique_prefix(world):
    world.rows.append(row(TWIN, 1, 20))
    assert [r["id"] for r in promote.find_run(world.rows, "EA106695-8", None)] == [11, 12]


def test_stale_features_are_an_error(world, monkeypatch, capsys):
    def stale():
        raise promote.ServingError("Features are for GW15")

    monkeypatch.setattr(promote, "load_latest_features", stale)
    assert promote.main(["--run-id", "ea106695"]) == 1
    assert capsys.readouterr().err == "Error: Features are for GW15\n"


def test_rollback_to_a_former_production_model(world, capsys):
    judged = {"kind": "new_recipe"}
    world.rows.append(row(TWIN, 1, 20, promoted=True, gate=judged))
    assert promote.main(["--rollback", "--run-id", TWIN]) == 0
    assert world.scored == []
    assert world.promoted[20]["kind"] == "rollback"
    assert world.promoted[20]["replaced_run_id"] == PRODUCTION
    assert world.promoted[20]["previous"] == judged
    assert "rolled back to ea106695" in capsys.readouterr().out


def test_rollback_refuses_a_model_that_never_was_production(world, capsys):
    assert promote.main(["--rollback", "--run-id", CANDIDATE]) == 3
    assert world.promoted == {}
    assert "was never production" in capsys.readouterr().out


def test_missing_file_is_an_error(world, monkeypatch, capsys):
    def missing(path):
        raise FileNotFoundError(f"Model file {path} is missing")

    world.rows.append(row(TWIN, 1, 20, promoted=True))
    monkeypatch.setattr(promote, "resolve_artefact", missing)
    assert promote.main(["--rollback", "--run-id", TWIN]) == 1
    assert world.promoted == {}
    assert capsys.readouterr().err.startswith("Error: Model file")


# The real scoring path, on a made-up league: two teams, one match each gameweek.

PLAYERS = list(range(1, 17))


def league():
    history, features = [], []
    rng = np.random.default_rng(0)
    for season, last in ((25, 37), (26, 16)):
        for gw in range(1, last + 1):
            for player in PLAYERS:
                home = player <= 8
                history.append({
                    "opta_code": player, "season_id": season, "gameweek_id": gw,
                    "fixture_id": gw, "opponent_team_id": 2 if home else 1, "was_home": home,
                    "total_points": int(rng.integers(0, 10)), "minutes": 90,
                    "ict_index": 1.0, "value": 50,
                })
                features.append({"opta_code": player, "season_id": season, "gameweek_id": gw,
                                 "pts": float(player % 7), "fixture_count_h1": 1})
    positions = pd.DataFrame([
        {"opta_code": p, "season_id": s, "element_type": p % 4 + 1}
        for s in (25, 26) for p in PLAYERS])
    return pd.DataFrame(history), positions, pd.DataFrame(features)


class Echo:
    def __init__(self, value=None):
        self.value = value

    def predict(self, X):
        return X["pts"].to_numpy() if self.value is None else np.full(len(X), self.value)


@pytest.fixture
def scoring(monkeypatch):
    history, positions, features = league()
    seen = {}

    def refitted(engine, recipe, horizon, folds):
        seen.setdefault("refitted", []).append(list(folds))
        return pd.DataFrame([
            {"season_id": s, "target_gw": t, "horizon": horizon, "opta_code": p,
             "predicted_points": float(p % 7)}
            for s, t in folds for p in PLAYERS])

    monkeypatch.setattr(promote, "_history", lambda: (history, positions))
    monkeypatch.setattr(promote.refit, "load_table", lambda engine: features)
    monkeypatch.setattr(promote.refit, "predict", refitted)
    monkeypatch.setattr(promote, "load_completed", lambda engine: {25: 37, 26: 16})
    monkeypatch.setattr(promote, "load_deadlines", lambda: {
        (s, gw): TRAINED + timedelta(days=1 if s == 26 else -1)
        for s, gw in zip(features["season_id"], features["gameweek_id"])})
    monkeypatch.setattr(promote, "resolve_artefact", lambda path: path)
    monkeypatch.setattr(promote.joblib, "load", lambda path: Echo())
    seen["features"] = features[(features["season_id"] == 26) & (features["gameweek_id"] == 16)]
    return seen


def test_refresh_scores_stored_incumbent_on_unseen_gameweeks(scoring):
    result = promote.judge(row(CANDIDATE, 1, 11), row(PRODUCTION, 1, 1, production=True),
                           scoring["features"])
    unseen = [(26, gw) for gw in range(4, 17)]
    assert scoring["refitted"] == [unseen]
    assert result.kind == "refresh" and result.passed, result.lines
    # the same predictions on both sides: the stored path and the refit path agree
    assert result.deltas["since_incumbent"]["mae"] == {"mean": 0.0, "low": 0.0, "high": 0.0}
    assert [r.name for r in result.rules] == [
        "alarm", "folds", "spearman_active", "mae", "model file"]


def test_new_recipe_scores_selection_and_holdout(scoring):
    result = promote.judge(row(CANDIDATE, 1, 11, trees=100),
                           row(PRODUCTION, 1, 1, production=True), scoring["features"])
    assert result.kind == "new_recipe" and not result.passed
    assert len(result.folds["selection"]) == 20 and len(result.folds["holdout"]) == 19


def test_first_model_uses_the_selection_folds(scoring):
    result = promote.judge(row(CANDIDATE, 1, 11), None, scoring["features"])
    assert result.kind == "first" and result.passed, result.lines
    assert scoring["refitted"] == [list(promote.SELECTION)]


@pytest.mark.parametrize("model, reason", [
    (Echo(), None), (Echo(np.nan), "not finite"), (object(), "cannot load and predict")])
def test_check_artefact(monkeypatch, model, reason):
    monkeypatch.setattr(promote, "resolve_artefact", lambda path: path)
    monkeypatch.setattr(promote.joblib, "load", lambda path: model)
    features = pd.DataFrame({"pts": [1.0, 2.0], "fixture_count_h1": [1, 0]})
    error = promote.check_artefact(row(CANDIDATE, 1, 11), features)
    assert error is None if reason is None else reason in error


# The registry writes.

class Recorder:
    def __init__(self, rowcount=1):
        self.statements, self.rowcount = [], rowcount

    def execute(self, statement, *args):
        self.statements.append(statement)
        return SimpleNamespace(rowcount=self.rowcount)


def test_save_run_never_touches_the_production_row(monkeypatch, tmp_path):
    conn = Recorder()
    monkeypatch.setattr(logger, "engine", SimpleNamespace(begin=lambda: nullcontext(conn)))
    monkeypatch.setattr(logger.joblib, "dump", lambda model, path: None)
    fold = dict(fold_index=0, validation_season_id=25, validation_gameweek_id=11,
                n_train_rows=1, n_val_rows=1, mae=1.0, rmse=1.0, r2=0.1)
    logger.save_run(
        run_id=uuid.uuid4(), run_at=TRAINED, triggered_by="manual", algorithm="random_forest",
        horizon=1, config_snapshot={}, fold_metrics=[fold], final_model=None, feature_cols=[],
        feature_importances={}, avg_metrics=dict(avg_mae=1, avg_rmse=1, avg_r2=0),
        artefacts_dir=tmp_path)
    assert [s.__visit_name__ for s in conn.statements] == ["insert", "insert"]
    values = conn.statements[1].compile().params
    assert values["is_production"] is False and values["promoted_at"] is None


def test_promote_demotes_then_promotes():
    conn = Recorder()
    logger.promote(conn, 11, 1, {"kind": "first"})
    demote, make = (s.compile().params for s in conn.statements)
    assert demote["is_production"] is False
    assert make["is_production"] is True and make["gate"] == {"kind": "first"}
    with pytest.raises(ValueError):
        logger.promote(Recorder(rowcount=0), 99, 1, {})
