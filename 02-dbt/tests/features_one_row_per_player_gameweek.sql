select season_id, opta_code, gameweek_id, count(*) as row_count
from {{ ref('player_gw_features') }}
group by season_id, opta_code, gameweek_id
having count(*) > 1
