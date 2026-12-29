# FPL Gaffer

Setup and the usual commands are in `README.md`, the frontend spec is `06-nextjs/SPEC.md` and the user's guide to it `06-nextjs/README.md`, evaluation method and results are in `03-ml/evaluation/RESULTS.md`.

## Commands beyond the README

- All Python tests: `scripts/run_tests.sh`. One stage: `cd 03-ml && ../.venv/bin/python -m pytest -q tests`.
- Repeat a weekly run from a saved download: `.venv/bin/python scripts/run_gameweek.py --from-raw backups/raw/<stamp>`.
- Judge a recipe on the design folds: `cd 03-ml && ../.venv/bin/python -m evaluation.run --recipe name=config_x.yaml`.
- Roll back a model: `cd 03-ml && ../.venv/bin/python promote.py --rollback --run-id <id> --horizon <1-3>`. Run IDs are in `notes.md`.

## Rules

- Never print values from `.env` or `06-nextjs/.env.local`. Refer to keys by name.
- Back up with `pg_dump -Fc` into `backups/` before anything that writes to the database, and rehearse on a copy. `run_gameweek.py` makes its own backup; `main.py`, `migrate.py`, `promote.py`, `predict.py`, `evaluate.py` and `dbt run` do not.
- Never commit `backups/` or `03-ml/artefacts/`. Stage files by name.
- Commits: `type: imperative summary`, lowercase.

## Contracts between stages

- `opta_code` identifies a player. `player_id`, `team_id` and `fixture_id` restart every season: never join on them without `season_id`.
- Models predict **one match**. Serving multiplies by the fixture rule and by availability (`03-ml/serving/rules.py`). Applying either in training would count it twice.
- For a prediction made at gameweek `v`, a training row counts only if `gw + h <= v`. Anything later is a label from the future.
- `config.yaml` uses every column of `player_gw_features` that it doesn't exclude. Add each new dbt column to its `exclude` list, or the recipe changes silently at the next training. The other recipes list their columns.
- `ml.model_artefacts` holds only a file name. The model itself is in `03-ml/artefacts`, not in git and not in a database dump.
- `ml.predictions` keeps one row per player, target gameweek and horizon. Running `predict.py` after a deadline overwrites the forecast made in time, and live scoring then skips that gameweek.
- `03-ml/evaluation/season.py` calls `select_squad()` in `04-optimizer` by position. Change both together.
- API types are copied by hand into `06-nextjs/src/lib/api.ts`. `Decimal` fields arrive as strings and are converted there.

## Gotchas

- Stages share package names (`db`, `registry`, `data`), so tests need one process per stage.
- `05-api/db` and `04-optimizer/db` merge into one package inside the API: it uses the API's `engine.py` and the optimiser's `schema.py`. An `__init__.py` in `05-api/db` breaks the import.
- Scripts in `.venv/bin` contain the absolute path of this folder and break when it moves. Use `.venv/bin/python -m <tool>`.
- dbt connects through its own profile, not `.env`. `run_gameweek.py` refuses to start if the two name different databases; by hand, nothing checks.
- `create_all()` never changes an existing table. A schema change needs a file in `01-db/migrations` and the same edit in that stage's `schema.py`.
- Six ingest tests are skipped unless `TEST_DATABASE_URL` names a migrated database ending in `_scratch`.
- `.gitignore` hides all `*.json` and `*.csv`: a new one needs an exception. The file has CRLF line endings, so edit it in binary mode.
- Prices, injury status and `ep_next` exist only as weekly snapshots. A gameweek that isn't ingested in time is lost.
- Gaps in the data: 2025/26 has no GW38, no snapshots before GW27, and its GW33 snapshot is a copy of GW32. 2026/27 has snapshots from GW16 on, and FPL gives no team `strength`, so `opponent_strength*` is empty.
- The API caches players for five minutes, so it can serve old numbers right after a run.

## Decisions

- **Only `promote.py` changes what is served.** Its rules in `evaluation/gate.py` were fixed before any candidate was scored. Never tune them to a candidate, and never resubmit an adjusted recipe on the same holdout. `--dry-run` scores the holdout too.
- **The holdout up to 2026/27 GW16 is used** for every model in `evaluation/leaderboard.yaml`. A new or changed recipe needs later gameweeks.
- **Compare with production plus the fixture rule**, not with raw production. The raw comparison once showed a gain that came from a single blank gameweek.
- **Main measure: Spearman within position, active players only.** The solver needs the order, and half of all players never play, so ties at 0 would decide it. MAE misleads: it rewards predictions that are too low.
- **Availability is a rule, not a feature**, because there are too few snapshots to learn from. Bonus and BPS stay out because they add nothing, not because they leak.
- **dbt builds full tables.** The incremental version loaded nothing for a new season, without an error, and was slower.
- **`transfer_cost: 2` saves transfers; it is not shown to win points.** Don't present it as a gain.
