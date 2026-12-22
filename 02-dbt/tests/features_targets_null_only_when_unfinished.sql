-- a target is NULL exactly when its gameweek is not finished
{% for h in [1, 2, 3] %}
select f.season_id, f.opta_code, f.gameweek_id, {{ h }} as horizon
from {{ ref('player_gw_features') }} f
left join archive.gameweeks g
    on g.season_id = f.season_id and g.gameweek_id = f.gameweek_id + {{ h }} and g.finished
where (f.pts_target_h{{ h }} is null) <> (g.gameweek_id is null)
   or (f.minutes_target_h{{ h }} is null) <> (g.gameweek_id is null)
{% if not loop.last %}union all{% endif %}
{% endfor %}
