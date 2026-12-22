-- A blank scores 0, unless the player moved: the old club blanks while he plays for the new one.
{% for h in [1, 2, 3] %}
select f.season_id, f.opta_code, f.gameweek_id, {{ h }} as horizon, f.pts_target_h{{ h }} as pts_target
from {{ ref('player_gw_features') }} f
left join {{ ref('player_gw_base') }} b
    on  b.season_id = f.season_id and b.opta_code = f.opta_code
    and b.gameweek_id = f.gameweek_id + {{ h }}
    and b.team_id <> f.team_id
where f.fixture_count_h{{ h }} = 0
  and f.pts_target_h{{ h }} <> 0
  and b.opta_code is null
{% if not loop.last %}union all{% endif %}
{% endfor %}
