-- MODEL: player_gw_features
-- Layer: processed (ML feature matrix)
-- Grain: one row per (season_id, opta_code, gameweek_id): every finished gameweek from
--        the player's first appearance to the season's last finished one, blanks included.
-- Purpose: backward-only form, upcoming fixtures and calendar-based targets.
-- Version: V2.0.0

-- Sources:
--   - {{ ref('player_gw_base') }}
--   - {{ ref('team_fixtures') }}
--   - archive.gameweeks
--   - archive.teams
--   - archive.player_snapshots

{{
    config(
        materialized='table',
        schema='processed',
        indexes=[
            {'columns': ['season_id', 'opta_code', 'gameweek_id'], 'unique': True},
            {'columns': ['season_id', 'gameweek_id']}
        ]
    )
}}

{% set player = 'season_id, opta_code' %}
{% set gw = 'gameweek_id' %}
{% set horizons = [1, 2, 3] %}

-- Form as of each played gameweek, current row included.
with form as (
    select
        season_id,
        opta_code,
        gameweek_id,
        lead(gameweek_id) over (partition by {{ player }} order by {{ gw }}) as next_gameweek_id,
        player_id,
        element_type,
        team_id,
        now_cost,
        gw_finished,
        was_home,
        team_h_score,
        team_a_score,
        opponent_team_id,
        opponent_strength,
        --previous rows
        {% for n in [1, 2] %}
        lag(total_points, {{ n }})      over (partition by {{ player }} order by {{ gw }}) as pts_lag_{{ n }},
        lag(opponent_team_id, {{ n }})  over (partition by {{ player }} order by {{ gw }}) as opponent_team_id_lag_{{ n }},
        lag(opponent_strength, {{ n }}) over (partition by {{ player }} order by {{ gw }}) as opponent_strength_lag_{{ n }},
        lag(was_home, {{ n }})          over (partition by {{ player }} order by {{ gw }}) as fixture_is_home_lag_{{ n }},
        {% endfor %}
        --current gameweek
        total_points, minutes, starts, goals_scored, assists, own_goals, penalties_missed,
        penalties_saved, clean_sheets, goals_conceded, saves, yellow_cards, red_cards,
        bonus, bps, influence, creativity, threat, ict_index, xG, xA, xGI, xGC,
        --season totals
        {{ cumulative_sum('total_points', player, gw) }} as pts_season_total,
        {% for column in ['minutes', 'goals_scored', 'assists', 'clean_sheets', 'goals_conceded',
                          'saves', 'yellow_cards', 'red_cards'] %}
        {{ cumulative_sum(column, player, gw) }} as {{ 'goals' if column == 'goals_scored' else column }}_season_total,
        {% endfor %}
        --rolling, per match
        {% for n in [3, 5] %}
        {{ rolling_avg('total_points', player, gw, n) }} as pts_rolling_{{ n }},
        {% endfor %}
        {% for column in ['minutes', 'starts', 'goals_scored', 'assists', 'clean_sheets', 'goals_conceded',
                          'saves', 'bonus', 'bps', 'influence', 'creativity', 'threat', 'ict_index',
                          'xG', 'xA', 'xGI', 'xGC'] %}
        {% for n in [3, 5] %}
        {{ rolling_avg(column, player, gw, n) }} as {{ 'goals' if column == 'goals_scored' else column }}_rolling_{{ n }},
        {% endfor %}
        {% endfor %}
        {% for column in ['yellow_cards', 'red_cards'] %}
        {{ rolling_avg(column, player, gw, 3) }} as {{ column }}_rolling_3,
        {% endfor %}
        --season per match
        {{ cumulative_sum('fixture_count', player, gw) }} as matches_season,
        {{ cumulative_sum('ict_index', player, gw) }}     as ict_season_total,
        {{ cumulative_sum('xGI', player, gw) }}           as xgi_season_total,
        {{ rolling_avg('sixty_min_games', player, gw, 5) }} as sixty_min_rate_5
    from {{ ref('player_gw_base') }}
),

spine as (
    select
        p.season_id,
        p.opta_code,
        g.gameweek_id
    from (
        select season_id, opta_code, min(gameweek_id) as first_gameweek_id
        from {{ ref('player_gw_base') }}
        group by season_id, opta_code
    ) p
    inner join archive.gameweeks g
        on g.season_id = p.season_id and g.finished and g.gameweek_id >= p.first_gameweek_id
),

-- Each snapshot holds until the next one.
snapshots as (
    select
        season_id,
        opta_code,
        team_id,
        status,
        chance_of_playing_next_round,
        fetched_gameweek_id,
        lead(fetched_gameweek_id) over (partition by {{ player }} order by fetched_gameweek_id) as next_fetched_gameweek_id
    from archive.player_snapshots
),

-- One row per spine row: the latest form and availability known at that gameweek.
panel as (
    select
        s.season_id,
        s.opta_code,
        s.gameweek_id,
        f.gameweek_id as form_gameweek_id,
        -- a snapshot fetched in this very gameweek knows about a transfer first
        case
            when sn.fetched_gameweek_id = s.gameweek_id then coalesce(sn.team_id, f.team_id)
            else f.team_id
        end as team_id,
        sn.status,
        sn.chance_of_playing_next_round
    from spine s
    inner join form f
        on  f.season_id = s.season_id
        and f.opta_code = s.opta_code
        and s.gameweek_id >= f.gameweek_id
        and (s.gameweek_id < f.next_gameweek_id or f.next_gameweek_id is null)
    left join snapshots sn
        on  sn.season_id = s.season_id
        and sn.opta_code = s.opta_code
        and s.gameweek_id >= sn.fetched_gameweek_id
        and (s.gameweek_id < sn.next_fetched_gameweek_id or sn.next_fetched_gameweek_id is null)
),

-- Team xG form over the last 6 played matches.
team_match_form as (
    select
        season_id,
        team_id,
        gameweek_id,
        fixture_id,
        avg(xg_for) over last_6     as xg_for_6,
        avg(xg_against) over last_6 as xg_against_6
    from {{ ref('team_fixtures') }}
    where xg_for is not null or xg_against is not null   -- played
    window last_6 as (
        partition by season_id, team_id
        order by gameweek_id, fixture_id
        rows between 5 preceding and current row
    )
),

team_form as (
    select
        season_id,
        team_id,
        gameweek_id,
        xg_for_6,
        xg_against_6,
        lead(gameweek_id) over (partition by season_id, team_id order by gameweek_id) as next_gameweek_id
    from (
        select distinct on (season_id, team_id, gameweek_id) *
        from team_match_form
        order by season_id, team_id, gameweek_id, fixture_id desc
    ) end_of_gameweek
),

-- Fixtures of gameweek + horizon, with opponent form as of gameweek_id (never later).
upcoming as (
    select
        tg.season_id,
        tg.team_id,
        tg.gameweek_id,
        h.horizon,
        count(*)                               as fixture_count,
        avg(tf.difficulty)                     as difficulty,
        bool_or(tf.is_home)                    as is_home,
        (array_agg(tf.opponent_team_id order by tf.difficulty desc nulls last, tf.fixture_id))[1] as opponent_team_id,
        avg(t.strength)                        as opponent_strength,
        avg(tf.is_home::int)                   as home_share,
        avg(opp.xg_for_6)                      as opponent_xg_for_6,
        avg(opp.xg_against_6)                  as opponent_xg_against_6
    from (select distinct season_id, team_id, gameweek_id from panel) tg
    cross join (values {% for h in horizons %}({{ h }}){{ ', ' if not loop.last }}{% endfor %}) as h (horizon)
    inner join {{ ref('team_fixtures') }} tf
        on tf.season_id = tg.season_id and tf.team_id = tg.team_id and tf.gameweek_id = tg.gameweek_id + h.horizon
    left join archive.teams t
        on t.season_id = tf.season_id and t.team_id = tf.opponent_team_id
    left join team_form opp
        on  opp.season_id = tg.season_id
        and opp.team_id = tf.opponent_team_id
        and tg.gameweek_id >= opp.gameweek_id
        and (tg.gameweek_id < opp.next_gameweek_id or opp.next_gameweek_id is null)
    group by tg.season_id, tg.team_id, tg.gameweek_id, h.horizon
)

select
    --identifiers
    p.opta_code,
    f.player_id,
    p.gameweek_id,
    p.season_id,
    --targets: NULL until the target gameweek is finished, 0 for a finished blank
    {% for h in horizons %}
    case when g{{ h }}.gameweek_id is not null then coalesce(b{{ h }}.total_points, 0)::smallint end as pts_target_h{{ h }},
    {% endfor %}
    --upcoming fixtures
    {% for h in horizons %}
    {{ fixture_horizon(h, 'u' ~ h) }},
    {% endfor %}
    --previous gameweeks
    {% for n in [1, 2] %}
    f.pts_lag_{{ n }},
    f.opponent_team_id_lag_{{ n }},
    f.opponent_strength_lag_{{ n }},
    f.fixture_is_home_lag_{{ n }},
    {% endfor %}
    --form as of form_gameweek_id
    f.total_points, f.pts_season_total, f.pts_rolling_3, f.pts_rolling_5, f.minutes, f.minutes_season_total, f.minutes_rolling_3, f.minutes_rolling_5,
    f.was_home, f.team_h_score, f.team_a_score, f.opponent_team_id, f.opponent_strength, f.gw_finished,
    f.starts, f.starts_rolling_3, f.starts_rolling_5,
    f.goals_scored, f.goals_season_total, f.goals_rolling_3, f.goals_rolling_5,
    f.assists, f.assists_season_total, f.assists_rolling_3, f.assists_rolling_5,
    f.own_goals, f.penalties_missed, f.penalties_saved,
    f.clean_sheets, f.clean_sheets_season_total, f.clean_sheets_rolling_3, f.clean_sheets_rolling_5,
    f.goals_conceded, f.goals_conceded_season_total, f.goals_conceded_rolling_3, f.goals_conceded_rolling_5,
    f.saves, f.saves_season_total, f.saves_rolling_3, f.saves_rolling_5,
    f.yellow_cards, f.yellow_cards_season_total, f.yellow_cards_rolling_3,
    f.red_cards, f.red_cards_season_total, f.red_cards_rolling_3,
    f.bonus, f.bonus_rolling_3, f.bonus_rolling_5,
    f.bps, f.bps_rolling_3, f.bps_rolling_5,
    f.influence, f.influence_rolling_3, f.influence_rolling_5,
    f.creativity, f.creativity_rolling_3, f.creativity_rolling_5,
    f.threat, f.threat_rolling_3, f.threat_rolling_5,
    f.ict_index, f.ict_index_rolling_3, f.ict_index_rolling_5,
    f.xG, f.xG_rolling_3, f.xG_rolling_5,
    f.xA, f.xA_rolling_3, f.xA_rolling_5,
    f.xGI, f.xGI_rolling_3, f.xGI_rolling_5,
    f.xGC, f.xGC_rolling_3, f.xGC_rolling_5,
    --player
    f.element_type,
    p.team_id,
    p.status,
    p.chance_of_playing_next_round,
    f.now_cost,
    --calendar targets for minutes
    {% for h in horizons %}
    case when g{{ h }}.gameweek_id is not null then coalesce(b{{ h }}.minutes, 0)::smallint end as minutes_target_h{{ h }},
    {% endfor %}
    --blank weeks and form age
    not exists (
        select 1 from {{ ref('team_fixtures') }} now_tf
        where now_tf.season_id = p.season_id
          and now_tf.team_id = p.team_id
          and now_tf.gameweek_id = p.gameweek_id
    ) and p.form_gameweek_id < p.gameweek_id as is_blank,
    p.form_gameweek_id,
    --season per match
    f.matches_season,
    f.pts_season_total::numeric          / nullif(f.matches_season, 0) as pts_per_match_season,
    f.minutes_season_total::numeric      / nullif(f.matches_season, 0) as minutes_per_match_season,
    f.ict_season_total                   / nullif(f.matches_season, 0) as ict_per_match_season,
    f.xgi_season_total                   / nullif(f.matches_season, 0) as xgi_per_match_season,
    f.clean_sheets_season_total::numeric / nullif(f.matches_season, 0) as clean_sheets_per_match_season,
    f.sixty_min_rate_5,
    --team and opponent form
    tm.xg_for_6     as team_xg_for_6,
    tm.xg_against_6 as team_xg_against_6,
    {% for h in horizons %}
    u{{ h }}.home_share            as fixture_home_share_h{{ h }},
    u{{ h }}.opponent_xg_for_6     as opponent_xg_for_6_h{{ h }},
    u{{ h }}.opponent_xg_against_6 as opponent_xg_against_6_h{{ h }}{{ ',' if not loop.last }}
    {% endfor %}
from panel p
inner join form f
    on f.season_id = p.season_id and f.opta_code = p.opta_code and f.gameweek_id = p.form_gameweek_id
left join team_form tm
    on  tm.season_id = p.season_id
    and tm.team_id = p.team_id
    and p.gameweek_id >= tm.gameweek_id
    and (p.gameweek_id < tm.next_gameweek_id or tm.next_gameweek_id is null)
{% for h in horizons %}
left join upcoming u{{ h }}
    on  u{{ h }}.season_id = p.season_id and u{{ h }}.team_id = p.team_id
    and u{{ h }}.gameweek_id = p.gameweek_id and u{{ h }}.horizon = {{ h }}
left join archive.gameweeks g{{ h }}
    on g{{ h }}.season_id = p.season_id and g{{ h }}.gameweek_id = p.gameweek_id + {{ h }} and g{{ h }}.finished
left join {{ ref('player_gw_base') }} b{{ h }}
    on  b{{ h }}.season_id = p.season_id and b{{ h }}.opta_code = p.opta_code
    and b{{ h }}.gameweek_id = p.gameweek_id + {{ h }}
{% endfor %}
