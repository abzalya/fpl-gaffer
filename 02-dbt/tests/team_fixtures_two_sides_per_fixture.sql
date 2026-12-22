-- one row per (season, fixture, team), and exactly two rows per fixture
select season_id, fixture_id, count(*) as row_count, count(distinct team_id) as team_count
from {{ ref('team_fixtures') }}
group by season_id, fixture_id
having count(*) <> 2 or count(distinct team_id) <> 2
