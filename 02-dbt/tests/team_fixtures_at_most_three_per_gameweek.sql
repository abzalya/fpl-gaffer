select season_id, team_id, gameweek_id, count(*) as fixture_count
from {{ ref('team_fixtures') }}
group by season_id, team_id, gameweek_id
having count(*) > 3
