#Declaring a pydantic api contract
#forecast route
from pydantic import BaseModel
from datetime import datetime

class ForecastResponse(BaseModel):
    made_at: datetime
    gameweek_id: int  # the first of the three gameweeks
