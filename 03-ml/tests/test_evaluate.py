"""evaluate.py without a database: the pure parts, and the run with its queries replaced."""

from datetime import datetime, timezone

import pandas as pd
import pytest

import evaluate

DEADLINE = datetime(2026, 2, 27, 18, 30, tzinfo=timezone.utc)


def panel():
    n = 24
    return pd.DataFrame({
        "season_id": 25, "target_gw": 28, "opta_code": range(1, n + 1),
        "position": [1, 2, 3, 4] * 6, "actual": [float(i % 7) for i in range(n)],
        "active": True, "fixture_count": 1,
        "pts_rolling_3": [float(i % 5) for i in range(n)],
        "minutes_rolling_3": [float(i * 3) for i in range(n)],
        "ict_index_rolling_3": [float(i % 3) for i in range(n)],
    })


def predictions(codes, when=DEADLINE):
    return pd.DataFrame({
        "opta_code": codes, "predicted_points": [c / 10 for c in codes],
        "predicted_at": when, "run_id": "run-1",
    })


def test_before_deadline_needs_every_prediction_in_time():
    on_time = pd.Series([DEADLINE, DEADLINE - pd.Timedelta(days=1)])
    assert evaluate.before_deadline(on_time, DEADLINE)
    late = pd.Series([DEADLINE, DEADLINE + pd.Timedelta(seconds=1)])
    assert not evaluate.before_deadline(late, DEADLINE)
    assert not evaluate.before_deadline(on_time, None)


def test_baselines_are_scored_on_the_same_players():
    # 4 players have no stored prediction; 99 is predicted but not in the panel.
    scores, missing = evaluate.score_group(panel(), predictions([*range(1, 21), 99]))
    assert missing == 4
    assert set(scores) == {"model", *evaluate.BASELINES}
    assert {s["n"] for s in scores.values()} == {24}
    assert scores["model"]["mae"] is not None and scores["pts_rolling_3+rule"]["mae"] is not None
    assert scores["minutes_rolling_3+rule"]["mae"] is None and scores["ict_index_rolling_3+rule"]["mae"] is None


def test_a_player_without_a_match_gets_a_baseline_of_zero(monkeypatch):
    seen = {}

    def record(frame, name):
        seen[name] = frame.set_index("opta_code")[name]
        return pd.DataFrame([dict.fromkeys(evaluate.METRICS, 0)])

    monkeypatch.setattr(evaluate, "score_predictions", record)
    fold = panel()
    fold.loc[fold["opta_code"] == 7, "fixture_count"] = 0
    evaluate.score_group(fold, predictions([*range(1, 25)]))
    for name in evaluate.BASELINES:
        assert seen[name][7] == 0
        assert seen[name][8] > 0
    assert seen["model"][7] == pytest.approx(0.7)   # stored predictions are used as they are


def test_run_id_and_flag_belong_to_the_model_row_only():
    scores, _ = evaluate.score_group(panel(), predictions([1, 2, 3]))
    rows = evaluate.evaluation_rows((25, 28, 1, DEADLINE), scores, "run-1", False)
    by_name = {row["name"]: row for row in rows}
    assert (by_name["model"]["run_id"], by_name["model"]["before_deadline"]) == ("run-1", False)
    assert all(by_name[n]["run_id"] is None and by_name[n]["before_deadline"] is None
               for n in evaluate.BASELINES)


@pytest.fixture
def store(monkeypatch):
    """ml.gw_evaluation as a dict; one finished group."""
    table = {}
    monkeypatch.setattr(evaluate, "load_groups", lambda conn: [(25, 28, 1, DEADLINE)])
    monkeypatch.setattr(evaluate, "load_scored",
                        lambda conn: {key[:3] for key in table if key[3] == "model"})
    monkeypatch.setattr(evaluate, "load_history", lambda conn: None)
    monkeypatch.setattr(evaluate, "load_positions", lambda conn: None)
    monkeypatch.setattr(evaluate, "build_panel", lambda *a: panel())
    monkeypatch.setattr(evaluate, "load_predictions", lambda conn, group: predictions(range(1, 25)))
    writes = []

    def save(conn, rows):
        writes.append(len(rows))
        for row in rows:
            table[(row["season_id"], row["gameweek_id"], row["horizon"], row["name"])] = row

    monkeypatch.setattr(evaluate, "store", save)
    return table, writes


def test_second_run_stores_nothing_new(store):
    table, writes = store
    assert evaluate.score_pending(None) == 1
    assert evaluate.score_pending(None) == 0
    assert writes == [4]
    assert evaluate.score_pending(None, recompute=True) == 1
    assert writes == [4, 4] and len(table) == 4


def stored_rows(groups):
    rows = []
    for gameweek, in_time, value in groups:
        scores = {name: dict.fromkeys(evaluate.METRICS, value) for name in ["model", *evaluate.BASELINES]}
        rows += evaluate.evaluation_rows((25, gameweek, 1), scores, "run-1", in_time)
    return pd.DataFrame(rows)


def test_summary_leaves_late_gameweeks_out():
    text = evaluate.summary(stored_rows([(28, False, 0.9), (29, True, 0.2), (30, True, 0.4)]))
    assert "predicted after the deadline (1): season 25 GW28 h1" in text
    mean = next(line for line in text.splitlines() if line.startswith("h1"))
    assert "0.3000" in mean and "gameweeks: 2" in mean and "too few gameweeks to conclude" in mean
    assert "0.9000" not in text


def test_summary_with_enough_gameweeks():
    text = evaluate.summary(stored_rows([(gw, True, 0.5) for gw in range(10, 18)]))
    assert "gameweeks: 8" in text and "too few" not in text


def test_missing_table_says_to_migrate(monkeypatch):
    monkeypatch.setattr(evaluate, "inspect", lambda conn: type("I", (), {"has_table": lambda *a, **k: False})())
    with pytest.raises(evaluate.EvaluationError, match="run 01-db/migrate.py first"):
        evaluate.check_tables(None)
