import pandas as pd
import pytest

import routers.forecast as forecast_router

MADE = pd.Timestamp("2026-12-23T18:05:00Z")


def serve(monkeypatch, *rows):
    monkeypatch.setattr(forecast_router, "load_players", lambda: pd.DataFrame(list(rows)))


def test_date_and_first_gameweek(client, monkeypatch):
    row = {"opta_code": 1, "forecast_at": MADE, "forecast_gameweek_id": 17}
    serve(monkeypatch, row, {**row, "opta_code": 2})
    response = client.get("/forecast")
    assert response.status_code == 200
    assert response.json() == {"made_at": "2026-12-23T18:05:00Z", "gameweek_id": 17}


@pytest.mark.parametrize("rows", [[], [{"opta_code": 1, "forecast_at": pd.NaT, "forecast_gameweek_id": None}]])
def test_no_forecast_is_404(client, monkeypatch, rows):
    serve(monkeypatch, *rows)
    response = client.get("/forecast")
    assert response.status_code == 404
    assert response.json() == {"detail": "No forecast found"}
