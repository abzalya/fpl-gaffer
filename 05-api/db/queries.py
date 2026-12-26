# Load the predictions from ml.predictions and training data from ml.training_runs
# Returns a DataFrame
# Version: 1.2.0

import pandas as pd
from cache import ttl_cache
from db.engine import engine

@ttl_cache(300)
def load_gameweeks():
    query = """
        select season_id, gameweek_id, deadline_time as deadline, is_next
        from archive.gameweeks
        where is_next = true
          and season_id = (select id from public.seasons where is_current = true);
    """
    df = pd.read_sql(query, engine)
    return df

@ttl_cache(300)
def load_players():
    query = """
        with
        current_season as (
            select id as season_id from public.seasons where is_current
        ),
        latest_predictions as (
            select max(features_gameweek_id) as features_gw
            from ml.predictions
            where season_id = (select season_id from current_season)
        ),
        latest_run as (
            select max(predicted_at) as forecast_at
            from ml.predictions
            where season_id = (select season_id from current_season)
              and features_gameweek_id = (select features_gw from latest_predictions)
        ),
        -- the fixture columns count forward from the gameweek the predictions were made at.
        -- without predictions, from the last finished gameweek (0 before the season starts).
        base_gameweek as (
            select coalesce(
                (select features_gw from latest_predictions),
                (select max(gameweek_id) from public.gameweeks
                 where finished and season_id = (select season_id from current_season)),
                0
            ) as base_gw
        ),
        -- aggregate raw fixtures into a JSON array per (player, gw).
        -- DGW players get two entries; BGW players get no row (null join = empty fixtures).
        player_fixtures_json as (
            select
                f.opta_code,
                f.fixture_gameweek_id,
                json_agg(json_build_object(
                    'is_home',     f.is_home,
                    'difficulty',  f.difficulty,
                    'opponent',    t.short_name
                ) order by f.difficulty desc) as fixtures
            from archive.player_future_fixtures f
            join public.teams t
                on  t.team_id    = case when f.is_home then f.team_a else f.team_h end
                and t.season_id  = f.season_id
            where f.season_id = (select season_id from current_season)
              and f.fixture_gameweek_id in (
                (select base_gw + 1 from base_gameweek),
                (select base_gw + 2 from base_gameweek),
                (select base_gw + 3 from base_gameweek)
            )
            group by f.opta_code, f.fixture_gameweek_id
        ),
        pivoted_predictions as (
            select
                opta_code,
                max(predicted_points) filter (where horizon = 1) as predicted_pts_h1,
                max(predicted_points) filter (where horizon = 2) as predicted_pts_h2,
                max(predicted_points) filter (where horizon = 3) as predicted_pts_h3
            from ml.predictions
            where season_id = (select season_id from current_season)
              and features_gameweek_id = (select features_gw from latest_predictions)
            group by opta_code
        )
        select
            p.opta_code,
            p.web_name                              as name,
            t.name                                  as club,
            t.short_name                            as club_short,
            case p.element_type
                when 1 then 'GKP'
                when 2 then 'DEF'
                when 3 then 'MID'
                when 4 then 'FWD'
            end                                     as position,
            round(p.now_cost::numeric / 10, 1)      as price,
            p.status,
            round(pred.predicted_pts_h1::numeric, 2) as predicted_pts_h1,
            round(pred.predicted_pts_h2::numeric, 2) as predicted_pts_h2,
            round(pred.predicted_pts_h3::numeric, 2) as predicted_pts_h3,
            fh1.fixtures                             as h1_fixtures,
            fh2.fixtures                             as h2_fixtures,
            fh3.fixtures                             as h3_fixtures,
            (select forecast_at from latest_run)     as forecast_at,
            (select features_gw + 1 from latest_predictions) as forecast_gameweek_id
        from public.players p
        left join public.teams t
            on  t.team_id    = p.team_id and t.season_id = p.season_id
        left join pivoted_predictions pred
            on  pred.opta_code = p.opta_code
        left join player_fixtures_json fh1
            on  fh1.opta_code = p.opta_code and fh1.fixture_gameweek_id = (select base_gw + 1 from base_gameweek)
        left join player_fixtures_json fh2
            on  fh2.opta_code = p.opta_code and fh2.fixture_gameweek_id = (select base_gw + 2 from base_gameweek)
        left join player_fixtures_json fh3
            on  fh3.opta_code = p.opta_code and fh3.fixture_gameweek_id = (select base_gw + 3 from base_gameweek)
        where p.season_id = (select season_id from current_season)
        order by p.element_type, pred.predicted_pts_h1 desc nulls last
    """
    df = pd.read_sql(query, engine)
    return df
