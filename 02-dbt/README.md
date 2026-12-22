# 02-dbt: feature tables

Turns the raw rows in `archive` into one feature row per player and gameweek in `processed`. All three models are full tables, rebuilt on every run in a few seconds.

| Model | One row per | What it holds |
|---|---|---|
| `team_fixtures` | season, match, side | The season calendar, played and scheduled, with difficulty and expected goals. |
| `player_gw_base` | season, player, gameweek played | A player's matches of one gameweek added up, with position and team. |
| `player_gw_features` | season, player, finished gameweek | Form up to that gameweek, the next three gameweeks' fixtures, and the points to predict. |

- A blank gameweek has a row in `player_gw_features`, and the points target for it is 0.
- Targets follow the calendar: `pts_target_h2` of gameweek 10 is the total of gameweek 12, also after a blank or a double.
- `player_id`, `team_id` and `fixture_id` are valid within one season only. Join seasons on `opta_code`.

Run it from this folder, with a profile named `fpl_gaffer` in `~/.dbt/profiles.yml`:

```bash
../.venv/bin/python -m dbt.cli.main run
```

```bash
../.venv/bin/python -m dbt.cli.main test
```

`scripts/run_gameweek.py` runs both. `analyses/lead-join-gap-fix.sql` is a one-time repair from season 2025/26 that has already been applied. Do not run it again.
