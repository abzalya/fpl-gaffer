-- MODEL: player_gw_base
-- Layer: processed (intermediate)
-- Grain: one row per (season_id, opta_code, gameweek_id), finished gameweeks only
-- Purpose: sums each player's fixtures into one gameweek row with position and team.
--          A blank gameweek has no row here; player_gw_features fills it in.
-- Version: V2.0.0

-- Sources:
--   - archive.player_gw_history
--   - archive.gameweeks
--   - archive.teams
--   - archive.player_snapshots
--   - public.players
--   - {{ ref('team_fixtures') }}

{{
    config(
        materialized='table',
        schema='processed',
        post_hook='analyze {{ this }}',
        indexes=[
            {'columns': ['season_id', 'opta_code', 'gameweek_id'], 'unique': True},
            {'columns': ['season_id', 'team_id', 'gameweek_id']}
        ]
    )
}}

{% set summed_counts = [
    'total_points', 'minutes', 'starts', 'goals_scored', 'assists', 'own_goals',
    'penalties_missed', 'clean_sheets', 'goals_conceded', 'saves', 'penalties_saved',
    'yellow_cards', 'red_cards', 'bonus', 'bps'
] %}

with gameweek_stats as (
    select
        h.season_id,
        h.opta_code,
        h.gameweek_id,
        {% for column in summed_counts %}
        sum(h.{{ column }})::smallint as {{ column }},
        {% endfor %}
        sum(h.influence)                  as influence,
        sum(h.creativity)                 as creativity,
        sum(h.threat)                     as threat,
        sum(h.ict_index)                  as ict_index,
        sum(h.expected_goals)             as xG,
        sum(h.expected_assists)           as xA,
        sum(h.expected_goal_involvements) as xGI,
        sum(h.expected_goals_conceded)    as xGC,
        count(*)::smallint                                   as fixture_count,
        (count(*) filter (where h.minutes >= 60))::smallint  as sixty_min_games,
        -- from the last fixture of the gameweek (highest fixture_id)
        {% for expression, name in [
            ('h.player_id', 'player_id'), ('h.was_home', 'was_home'),
            ('h.team_h_score', 'team_h_score'), ('h.team_a_score', 'team_a_score'),
            ('h.value', 'now_cost'), ('h.opponent_team_id', 'opponent_team_id'), ('tf.team_id', 'team_id')
        ] %}
        (array_agg({{ expression }} order by h.fixture_id desc))[1] as {{ name }},
        {% endfor %}
        avg(t.strength)                          as opponent_strength
    from archive.player_gw_history h
    inner join archive.gameweeks g
        on g.season_id = h.season_id and g.gameweek_id = h.gameweek_id and g.finished
    left join {{ ref('team_fixtures') }} tf
        on tf.season_id = h.season_id and tf.fixture_id = h.fixture_id and tf.is_home = h.was_home
    left join archive.teams t
        on t.season_id = h.season_id and t.team_id = h.opponent_team_id
    group by h.season_id, h.opta_code, h.gameweek_id
),

-- Position is constant within a season, so the latest snapshot speaks for all of it.
snapshot_position as (
    select distinct on (season_id, opta_code)
        season_id,
        opta_code,
        element_type
    from archive.player_snapshots
    order by season_id, opta_code, fetched_gameweek_id desc
),

-- Each snapshot holds until the next one.
availability as (
    select
        season_id,
        opta_code,
        status,
        chance_of_playing_next_round,
        fetched_gameweek_id,
        lead(fetched_gameweek_id) over (
            partition by season_id, opta_code order by fetched_gameweek_id
        ) as next_fetched_gameweek_id
    from archive.player_snapshots
)

select
    s.opta_code,
    s.player_id,
    s.gameweek_id,
    s.season_id,
    {% for column in summed_counts %}
    s.{{ column }},
    {% endfor %}
    s.influence,
    s.creativity,
    s.threat,
    s.ict_index,
    s.xG,
    s.xA,
    s.xGI,
    s.xGC,
    s.fixture_count,
    s.sixty_min_games,
    s.was_home,
    s.team_h_score,
    s.team_a_score,
    coalesce(sp.element_type, p.element_type) as element_type,
    s.team_id,
    a.status,
    a.chance_of_playing_next_round,
    s.now_cost,
    s.opponent_team_id,
    s.opponent_strength,
    true as gw_finished
from gameweek_stats s
left join snapshot_position sp
    on sp.season_id = s.season_id and sp.opta_code = s.opta_code
left join public.players p
    on p.season_id = s.season_id and p.opta_code = s.opta_code
left join availability a
    on  a.season_id = s.season_id
    and a.opta_code = s.opta_code
    and s.gameweek_id >= a.fetched_gameweek_id
    and (s.gameweek_id < a.next_fetched_gameweek_id or a.next_fetched_gameweek_id is null)
