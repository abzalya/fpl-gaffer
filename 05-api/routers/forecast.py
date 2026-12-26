#GET /forecast - returns when the forecast behind /players was made and its first gameweek
# Version: 1.0.0
import pandas as pd
from fastapi import APIRouter, HTTPException
from contracts.forecast import ForecastResponse
from db.queries import load_players

router = APIRouter()

# read from the cached player list, so the date always belongs to the numbers in /players
@router.get("/forecast", response_model=ForecastResponse)
def get_forecast():
    df = load_players()

    if df.empty or pd.isna(df.iloc[0]["forecast_at"]):
        raise HTTPException(status_code=404, detail="No forecast found")

    row = df.iloc[0]
    return ForecastResponse(made_at=row["forecast_at"], gameweek_id=int(row["forecast_gameweek_id"]))
