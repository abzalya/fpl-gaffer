import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

import main_runner
from data import loader
from errors import OptimizerInputError, PredictionsUnavailableError

SQUAD_SIZE = {"GKP": 2, "DEF": 5, "MID": 5, "FWD": 3}


def predictions():
    rows = []
    for base, (position, count) in enumerate(SQUAD_SIZE.items(), start=1):
        for n in range(count):
            code = base * 100 + n
            for horizon in (1, 2, 3):
                rows.append({
                    "opta_code": code, "predicted_points": 3.0, "predicted_gameweek_id": 9 + horizon,
                    "season_id": 25, "horizon": horizon, "web_name": f"P{code}", "first_name": "F",
                    "second_name": f"P{code}", "team": f"Club{len(rows) // 3 % 6}",
                    "position": position, "price": 4.0,
                })
    return pd.DataFrame(rows)


def user_input(codes=None):
    return {
        "existing_squad": None if codes is None else [{"opta_code": c, "locked": False} for c in codes],
        "chips": {"wildcard": False, "free_hit": False, "bench_boost": False, "triple_captain": False},
        "bank": 0.0, "free_transfers": 1, "horizon": 3,
    }


@pytest.fixture
def logged(monkeypatch):
    calls = []
    monkeypatch.setattr(main_runner, "save_log", lambda **kwargs: calls.append(kwargs))
    monkeypatch.setattr(main_runner, "load_predictions", predictions)
    return calls


def test_return_shape(logged):
    result = main_runner.run_optimizer(user_input())

    assert set(result) == {"status", "horizon", "solve_time_ms", "error_message", "squad", "transfers_in", "transfers_out"}
    assert result["status"] == "optimal"
    assert len(logged) == 1


def test_excluded_players_reach_the_solver(logged, monkeypatch):
    df = predictions()
    spare = df[df.opta_code == 100].assign(opta_code=150, predicted_points=1.0, web_name="P150", team="Spare")
    monkeypatch.setattr(main_runner, "load_predictions", lambda: pd.concat([df, spare], ignore_index=True))

    result = main_runner.run_optimizer({**user_input(), "excluded_players": [100]})

    codes = {p["opta_code"] for p in result["squad"]["squad"]}
    assert 150 in codes
    assert 100 not in codes
    assert logged[0]["input_params"]["excluded_players"] == [100]


@pytest.mark.parametrize("sent, used", [({}, 100), ({"budget": None}, 100), ({"budget": 100}, 100), ({"budget": 61.5}, 61.5)])
def test_budget_of_a_new_squad(logged, sent, used):
    result = main_runner.run_optimizer({**user_input(), **sent})  # 15 players at 4.0 cost 60.0

    assert result["status"] == "optimal"
    assert logged[0]["budget"] == used


def test_budget_too_small_for_any_squad(logged):
    result = main_runner.run_optimizer({**user_input(), "budget": 59.9})

    assert result["status"] == "infeasible"
    assert result["squad"] is None


def test_budget_above_the_rules_is_rejected(logged):
    with pytest.raises(OptimizerInputError, match=r"^The rules stop at 100\.0m\.$"):
        main_runner.run_optimizer({**user_input(), "budget": 100.1})
    assert logged == []


def test_unknown_existing_player_is_rejected(logged):
    with pytest.raises(OptimizerInputError, match="^No predictions for players: 7, 999$"):
        main_runner.run_optimizer(user_input([999, 100, 7]))
    assert logged == []


def test_missing_horizon_is_rejected(logged, monkeypatch):
    df = predictions()
    df = df[~((df.opta_code.isin([100, 200])) & (df.horizon == 2))]
    monkeypatch.setattr(main_runner, "load_predictions", lambda: df)

    with pytest.raises(PredictionsUnavailableError, match="^2 players lack"):
        main_runner.run_optimizer(user_input())
    assert logged == []


def test_importing_main_runner_skips_the_personal_squad():
    code = "import sys, main_runner; print('tests.temporary_input' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], cwd=Path(main_runner.__file__).parent,
                         capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"


@pytest.mark.parametrize("gameweek", [None, 37])
def test_loader_binds_parameters_and_scopes_the_season(monkeypatch, gameweek):
    seen = {}

    def fake_read_sql(sql, con, params=None):
        seen.update(sql=str(sql), params=params)
        return predictions()

    monkeypatch.setattr(loader.pd, "read_sql", fake_read_sql)
    loader.load_predictions(gameweek)

    assert seen["params"] == {"features_gameweek_id": gameweek}
    assert ":features_gameweek_id" in seen["sql"]
    assert "37" not in seen["sql"]
    assert "where is_current" in seen["sql"]
    assert "pl.season_id = p.season_id" in seen["sql"]
    assert "t.season_id = pl.season_id" in seen["sql"]


def test_loader_raises_when_there_are_no_predictions(monkeypatch):
    monkeypatch.setattr(loader.pd, "read_sql", lambda *args, **kwargs: pd.DataFrame())

    with pytest.raises(PredictionsUnavailableError, match="Run 03-ml/predict.py"):
        loader.load_predictions()
