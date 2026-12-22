#GET /players - returns the player details from a custom query
# Version: 1.2.0
import json
import logging
import pandas as pd
from fastapi import APIRouter, HTTPException
from contracts.players import PlayerResponse
from db.queries import load_players


router = APIRouter()
logger = logging.getLogger(__name__)

# a row without one of these cannot be picked, so it is left out of the list
REQUIRED_COLUMNS = ("position", "club", "club_short", "price")


def _none_if_nan(value):
    # fixture columns hold lists, which pd.isna would check element by element
    return None if pd.api.types.is_scalar(value) and pd.isna(value) else value


def _parse_fixtures(raw, horizon: int) -> list[dict]:
    if raw is None:
        return []
    entries = raw if isinstance(raw, list) else json.loads(raw)
    return [
        {
            "horizon": horizon,
            "is_home": e["is_home"],
            "difficulty": e["difficulty"],
            "opponent": e["opponent"],
        }
        for e in entries
        if e.get("opponent") is not None
    ]


@router.get("/players", response_model=list[PlayerResponse])
def get_players():
    df = load_players()

    if df.empty:
        raise HTTPException(status_code=404, detail="No player details found")

    response = []
    skipped = []
    for record in df.to_dict(orient="records"):
        player = {key: _none_if_nan(value) for key, value in record.items()}
        if any(player[column] is None for column in REQUIRED_COLUMNS):
            skipped.append(player["opta_code"])
        else:
            response.append(player)

    if skipped:
        logger.warning("Skipped %d incomplete player rows, opta_codes: %s", len(skipped), skipped[:10])

    players = [
        {
            "opta_code": player["opta_code"],
            "name": player["name"],
            "club": player["club"],
            "club_short": player["club_short"],
            "position": player["position"],
            "price": player["price"],
            "status": player["status"],
            "predicted_pts_h1": player["predicted_pts_h1"],
            "predicted_pts_h2": player["predicted_pts_h2"],
            "predicted_pts_h3": player["predicted_pts_h3"],
            "fixtures": [
                *_parse_fixtures(player["h1_fixtures"], 1),
                *_parse_fixtures(player["h2_fixtures"], 2),
                *_parse_fixtures(player["h3_fixtures"], 3),
            ],
        }
        for player in response
    ]

    return [PlayerResponse(**p) for p in players]