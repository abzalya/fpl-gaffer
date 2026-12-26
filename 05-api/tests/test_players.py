import logging

import numpy as np
import pandas as pd
import pytest

import routers.players as players_router
from config import ALLOWED_ORIGINS


def row(opta_code, **changes):
    return {
        "opta_code": opta_code,
        "name": f"Player {opta_code}",
        "club": "Arsenal",
        "club_short": "ARS",
        "position": "MID",
        "price": 5.5,
        "status": "a",
        "predicted_pts_h1": 2.5,
        "predicted_pts_h2": np.nan,
        "predicted_pts_h3": None,
        "h1_fixtures": [{"is_home": True, "difficulty": 3, "opponent": "CHE"}],
        "h2_fixtures": None,
        "h3_fixtures": np.nan,
        **changes,
    }


def serve(monkeypatch, *rows):
    monkeypatch.setattr(players_router, "load_players", lambda: pd.DataFrame(list(rows)))


@pytest.mark.parametrize("column", ["position", "club", "club_short", "price"])
def test_incomplete_row_is_skipped_and_logged_once(client, monkeypatch, caplog, column):
    serve(monkeypatch, row(1), row(2, **{column: None}), row(3))
    with caplog.at_level(logging.WARNING):
        response = client.get("/players")
    assert response.status_code == 200
    assert [p["opta_code"] for p in response.json()] == [1, 3]
    warnings = [r for r in caplog.records if r.name == "routers.players"]
    assert len(warnings) == 1
    assert warnings[0].getMessage() == "Skipped 1 incomplete player rows, opta_codes: [2]"


def test_warning_lists_at_most_ten_codes(client, monkeypatch, caplog):
    serve(monkeypatch, row(1), *[row(code, position=None) for code in range(2, 14)])
    client.get("/players")
    assert "Skipped 12 incomplete player rows" in caplog.text
    assert str(list(range(2, 12))) in caplog.text


def test_null_status_and_missing_predictions_survive(client, monkeypatch):
    serve(monkeypatch, row(1, status=None), row(2))
    response = client.get("/players")
    assert response.status_code == 200
    first, second = response.json()
    assert first["status"] is None
    assert second["status"] == "a"
    assert first["predicted_pts_h1"] == 2.5
    assert first["predicted_pts_h2"] is None
    assert first["predicted_pts_h3"] is None
    assert first["price"] == "5.5"
    assert first["fixtures"] == [{"horizon": 1, "is_home": True, "difficulty": 3, "opponent": "CHE"}]


@pytest.mark.parametrize("path", ["/players", "/gameweek/next", "/forecast"])
def test_database_unavailable_is_503_with_cors_header(client, path):
    # the real loader against the unreachable database from conftest
    response = client.get(path, headers={"origin": ALLOWED_ORIGINS[0]})
    assert response.status_code == 503
    assert response.json() == {"detail": "The database is unavailable."}
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGINS[0]
