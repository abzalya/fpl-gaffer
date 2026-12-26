import copy

import pytest
from sqlalchemy.exc import OperationalError

import routers.optimize as optimize_router
from errors import OptimizerInputError, PredictionsUnavailableError

SQUAD = [{"opta_code": code, "locked": False} for code in range(1, 16)]
NO_CHIPS = {"wildcard": False, "free_hit": False, "bench_boost": False, "triple_captain": False}
BODY = {"existing_squad": SQUAD, "chips": NO_CHIPS, "bank": 0.5, "free_transfers": 1, "horizon": 3}

OPTIMAL = {
    "status": "optimal",
    "horizon": 3,
    "solve_time_ms": 12,
    "error_message": None,
    "squad": {"squad": []},
    "transfers_in": None,
    "transfers_out": None,
}


@pytest.fixture
def calls(monkeypatch):
    received = []
    monkeypatch.setattr(optimize_router, "run_optimizer", lambda body: received.append(body) or OPTIMAL)
    return received


def raising(monkeypatch, exc):
    def fake(body):
        raise exc
    monkeypatch.setattr(optimize_router, "run_optimizer", fake)


def returning(monkeypatch, **changes):
    monkeypatch.setattr(optimize_router, "run_optimizer", lambda body: {**OPTIMAL, "squad": None, **changes})


def body_with(**changes):
    return {**copy.deepcopy(BODY), **changes}


@pytest.mark.parametrize("changes", [
    {"existing_squad": [{"opta_code": 0, "locked": False}] + SQUAD[1:]},
    {"existing_squad": [{"opta_code": -1, "locked": False}] + SQUAD[1:]},
    {"existing_squad": SQUAD[:14]},
    {"existing_squad": SQUAD + [{"opta_code": 16, "locked": False}]},
    {"existing_squad": SQUAD[:14] + SQUAD[:1]},
    {"existing_squad": SQUAD + SQUAD[:1]},
    {"bank": -0.1},
    {"bank": 100.1},
    {"free_transfers": -1},
    {"free_transfers": 6},
    {"horizon": 0},
    {"horizon": 4},
    {"horizon": 99},
    {"chips": {**NO_CHIPS, "wildcard": True, "free_hit": True}},
    {"chips": {**NO_CHIPS, "bench_boost": True, "triple_captain": True}},
    {"chips": {name: True for name in NO_CHIPS}},
])
def test_out_of_bounds_is_422_and_never_reaches_the_optimiser(client, calls, changes):
    response = client.post("/optimize", json=body_with(**changes))
    assert response.status_code == 422
    assert calls == []


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_bank_is_422(client, calls, value):
    # httpx refuses to encode these, so send the raw JSON a client could send
    raw = ('{"existing_squad": null, "chips": {"wildcard": false, "free_hit": false, "bench_boost": false, '
           f'"triple_captain": false}}, "bank": {value}, "free_transfers": 1, "horizon": 1}}')
    response = client.post("/optimize", content=raw, headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert calls == []


@pytest.mark.parametrize("changes", [
    {"bank": 0}, {"bank": 100}, {"free_transfers": 0}, {"free_transfers": 5},
    {"horizon": 1}, {"horizon": 3}, {"chips": {**NO_CHIPS, "wildcard": True}},
])
def test_limits_are_accepted(client, calls, changes):
    assert client.post("/optimize", json=body_with(**changes)).status_code == 200
    assert len(calls) == 1


@pytest.mark.parametrize("squad", [[], None])
def test_empty_squad_reaches_the_optimiser_as_none(client, calls, squad):
    assert client.post("/optimize", json=body_with(existing_squad=squad)).status_code == 200
    assert calls[0]["existing_squad"] is None


@pytest.mark.parametrize("sent, received", [({}, []), ({"excluded_players": [7, 8]}, [7, 8])])
def test_excluded_players_reach_the_optimiser(client, calls, sent, received):
    assert client.post("/optimize", json=body_with(**sent)).status_code == 200
    assert calls[0]["excluded_players"] == received


@pytest.mark.parametrize("sent, received", [({}, None), ({"budget": None}, None), ({"budget": 95.5}, 95.5)])
def test_budget_of_a_new_squad_reaches_the_optimiser(client, calls, sent, received):
    assert client.post("/optimize", json=body_with(existing_squad=None, **sent)).status_code == 200
    assert calls[0]["budget"] == received


@pytest.mark.parametrize("changes", [
    {"existing_squad": None, "budget": 0},
    {"existing_squad": None, "budget": -1},
    {"budget": 100},  # with the 15 of BODY
])
def test_bad_budget_is_422(client, calls, changes):
    assert client.post("/optimize", json=body_with(**changes)).status_code == 422
    assert calls == []


def test_excluded_players_must_be_numbers(client, calls):
    assert client.post("/optimize", json=body_with(excluded_players=["Selwyn"])).status_code == 422
    assert calls == []


def test_input_error_is_422_with_its_message(client, monkeypatch):
    raising(monkeypatch, OptimizerInputError("No predictions for players: 7"))
    response = client.post("/optimize", json=BODY)
    assert response.status_code == 422
    assert response.json() == {"detail": "No predictions for players: 7"}


def test_infeasible_is_422_with_the_reason(client, monkeypatch):
    returning(monkeypatch, status="infeasible", error_message="No legal squad fits.")
    response = client.post("/optimize", json=BODY)
    assert response.status_code == 422
    assert response.json() == {"detail": "No legal squad fits."}


def test_infeasible_without_a_reason_still_has_a_detail(client, monkeypatch):
    returning(monkeypatch, status="infeasible", error_message=None)
    assert client.post("/optimize", json=BODY).json()["detail"]


def test_missing_predictions_is_503(client, monkeypatch):
    raising(monkeypatch, PredictionsUnavailableError("No predictions for the current season."))
    response = client.post("/optimize", json=BODY)
    assert response.status_code == 503
    assert response.json() == {"detail": "No predictions for the current season."}


@pytest.mark.parametrize("status", ["error", "unbounded"])
def test_other_status_is_500_without_internals(client, monkeypatch, status):
    returning(monkeypatch, status=status, error_message="secret /path/to/cbc")
    response = client.post("/optimize", json=BODY)
    assert response.status_code == 500
    assert response.json() == {"detail": "The optimiser failed. Check the API log."}


def test_unexpected_exception_is_500_without_internals_and_is_logged(client, monkeypatch, caplog):
    raising(monkeypatch, KeyError("secret internals"))
    response = client.post("/optimize", json=BODY)
    assert response.status_code == 500
    assert response.json() == {"detail": "The optimiser failed. Check the API log."}
    assert "secret internals" not in response.text
    assert "secret internals" in caplog.text


def test_database_error_is_503_with_cors_header(client, monkeypatch):
    raising(monkeypatch, OperationalError("select 1", {}, Exception("secret host")))
    response = client.post("/optimize", json=BODY, headers={"origin": allowed_origin()})
    assert response.status_code == 503
    assert response.json() == {"detail": "The database is unavailable."}
    assert response.headers["access-control-allow-origin"] == allowed_origin()


def allowed_origin():
    from config import ALLOWED_ORIGINS
    return ALLOWED_ORIGINS[0]
