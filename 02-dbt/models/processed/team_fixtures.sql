-- MODEL: team_fixtures
-- Layer: processed (intermediate)
-- Grain: one row per (season_id, fixture_id, team_id), both sides of every match
-- Purpose: the season calendar per team, played and still scheduled.
-- Version: V1.0.0

-- Sources:
--   - archive.player_gw_history       (played fixtures, expected goals)
--   - archive.player_future_fixtures  (scheduled fixtures, difficulty)
--   - archive.gameweeks

{{
    config(
        materialized='table',
        schema='processed',
        post_hook='analyze {{ this }}',
        indexes=[
            {'columns': ['season_id', 'fixture_id', 'team_id'], 'unique': True},
            {'columns': ['season_id', 'team_id', 'gameweek_id']}
        ]
    )
}}

-- A player's opponent gives the other side's team:
-- away rows name the home team, home rows name the away team.
with played as (
    select
        season_id,
        fixture_id,
        gameweek_id,
        max(opponent_team_id) filter (where not was_home) as home_team_id,
        max(opponent_team_id) filter (where was_home)     as away_team_id,
        sum(expected_goals) filter (where was_home)       as home_xg,
        sum(expected_goals) filter (where not was_home)   as away_xg
    from archive.player_gw_history
    group by season_id, fixture_id, gameweek_id
),

latest_fetch as (
    select season_id, fixture_id, max(fetched_gameweek_id) as fetched_gameweek_id
    from archive.player_future_fixtures
    group by season_id, fixture_id
),

-- One row per fixture as last fetched. Difficulty differs per side.
announced as (
    select
        ff.season_id,
        ff.fixture_id,
        max(ff.fixture_gameweek_id)                        as gameweek_id,
        max(ff.team_h)                                     as home_team_id,
        max(ff.team_a)                                     as away_team_id,
        max(ff.difficulty) filter (where ff.is_home)       as home_difficulty,
        max(ff.difficulty) filter (where not ff.is_home)   as away_difficulty
    from archive.player_future_fixtures ff
    inner join latest_fetch lf
        on  lf.season_id = ff.season_id
        and lf.fixture_id = ff.fixture_id
        and lf.fetched_gameweek_id = ff.fetched_gameweek_id
    group by ff.season_id, ff.fixture_id
),

fixtures as (
    select
        p.season_id,
        p.gameweek_id,
        p.fixture_id,
        p.home_team_id,
        p.away_team_id,
        a.home_difficulty,
        a.away_difficulty,
        p.home_xg,
        p.away_xg
    from played p
    left join announced a
        on a.season_id = p.season_id and a.fixture_id = p.fixture_id

    union all

    select
        a.season_id,
        a.gameweek_id,
        a.fixture_id,
        a.home_team_id,
        a.away_team_id,
        a.home_difficulty,
        a.away_difficulty,
        null::numeric as home_xg,
        null::numeric as away_xg
    from announced a
    where a.gameweek_id is not null   -- postponed, no new date yet
      and not exists (
          select 1 from played p
          where p.season_id = a.season_id and p.fixture_id = a.fixture_id
      )
)

select
    f.season_id,
    f.gameweek_id,
    f.fixture_id,
    side.team_id,
    side.opponent_team_id,
    side.is_home,
    side.difficulty,
    coalesce(g.finished, false) as is_finished,
    side.xg_for,
    side.xg_against
from fixtures f
cross join lateral (
    values
        (f.home_team_id, f.away_team_id, true,  f.home_difficulty, f.home_xg, f.away_xg),
        (f.away_team_id, f.home_team_id, false, f.away_difficulty, f.away_xg, f.home_xg)
) as side (team_id, opponent_team_id, is_home, difficulty, xg_for, xg_against)
left join archive.gameweeks g
    on g.season_id = f.season_id and g.gameweek_id = f.gameweek_id
