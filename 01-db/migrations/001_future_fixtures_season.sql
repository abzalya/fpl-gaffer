-- archive.player_future_fixtures gets a season: fixture_id restarts every season.
-- Safe on a fresh database created from db/schema.py, which already has the column and constraint.

alter table archive.player_future_fixtures
    add column if not exists season_id smallint;

-- Every existing row was written by code that only ever ran for season 25.
update archive.player_future_fixtures
    set season_id = 25
    where season_id is null;

alter table archive.player_future_fixtures
    alter column season_id set not null;

alter table archive.player_future_fixtures
    drop constraint if exists uq_future_fixtures_player_fixture;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'uq_future_fixtures_player_fixture_season'
          and conrelid = 'archive.player_future_fixtures'::regclass
    ) then
        alter table archive.player_future_fixtures
            add constraint uq_future_fixtures_player_fixture_season
            unique (opta_code, fixture_id, season_id);
    end if;
end
$$;
