# Load the predictions from ml.predictions and training data from ml.training_runs
# Returns a DataFrame
# Version: 1.0.0

import pandas as pd
from sqlalchemy import text
from db.engine import engine
from errors import PredictionsUnavailableError

# Scoped to the current season. The gameweek defaults to the latest one with predictions in that season.
PREDICTIONS_QUERY = text("""
    with current_season as (
        select id from public.seasons where is_current
    )
    select p.opta_code, p.predicted_points, p.predicted_gameweek_id, p.season_id, p.horizon,  pl.web_name, pl.first_name, pl.second_name, t.name as team,
        case
        when pl.element_type = 1 then 'GKP'
        when pl.element_type = 2 then 'DEF'
        when pl.element_type = 3 then 'MID'
        when pl.element_type = 4 then 'FWD'
        end as position,
        round(pl.now_cost / 10.0, 1) as price
    from ml.predictions p
    join public.players pl
        on pl.opta_code = p.opta_code and pl.season_id = p.season_id
    join public.teams t
        on t.team_id = pl.team_id and t.season_id = pl.season_id
    where p.season_id = (select id from current_season)
        and p.features_gameweek_id = coalesce(
            cast(:features_gameweek_id as integer),
            (select max(features_gameweek_id) from ml.predictions
             where season_id = (select id from current_season))
        )
""")

def load_predictions(features_gameweek_id: int | None = None):
    df = pd.read_sql(PREDICTIONS_QUERY, engine, params={"features_gameweek_id": features_gameweek_id})
    if df.empty:
        raise PredictionsUnavailableError("No predictions for the current season. Run 03-ml/predict.py.")
    return df
