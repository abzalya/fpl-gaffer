with history_seasons as (
    select distinct h.season_id
    from archive.player_gw_history h
    inner join archive.gameweeks g
        on g.season_id = h.season_id and g.gameweek_id = h.gameweek_id and g.finished
),

last_finished as (
    select season_id, max(gameweek_id) as gameweek_id
    from archive.gameweeks
    where finished
    group by season_id
),

last_built as (
    select season_id, max(gameweek_id) as gameweek_id
    from {{ ref('player_gw_features') }}
    group by season_id
)

select s.season_id, l.gameweek_id as last_finished_gameweek, b.gameweek_id as last_built_gameweek
from history_seasons s
inner join last_finished l on l.season_id = s.season_id
left join last_built b on b.season_id = s.season_id
where b.gameweek_id is distinct from l.gameweek_id
