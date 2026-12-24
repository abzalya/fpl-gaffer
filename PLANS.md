# Plans

Finished work is in `notes.md`. Known limits for users are in the README.

## In progress

Nothing.

## Next

**Run the weekly command before the GW17 deadline, 26 December 2026, 11:00 UTC.** The stored h2 and h3 predictions come from the model before the promotion, and the injury news is from 23 December. It is also the first live run that downloads the data itself: the last one used a saved download.

### 1. Squad quality

Injury news and the bench look more promising than another algorithm: in replays half of the gameweeks had a starter who did not play.

1. Keep players who cannot play out of the solver's pool, unless the user owns them. Someone who has left the league is worth 0 points but is cheap, so he can end up on the bench.
2. A bench that is worth something. Today it is filled by price alone (`bench_cost_modifier: 0.01`). Value substitutes by their chance of coming on, then look at that modifier again. After 1.
3. Don't charge for a transfer that would be lost: with five free ones saved, a sixth expires, but the solver still asks 2 points for each.
4. Bench Boost counts all 15 players in every gameweek planned, although the chip lasts one. Idea: pick starters within the 15 for the later gameweeks.
5. Injuries beyond the next gameweek. Chance of playing is used at h1 only. Needs a season of weekly snapshots.
6. Real selling prices (FPL keeps half of a rise). Needs the user's purchase prices.

### 2. Automation and going public

1. **CI on GitHub Actions:** the Python tests, a linter, `dbt parse`, frontend lint and build. Nothing blocks this.
2. **Protect forecasts after the deadline.** `predict.py` only warns, then overwrites the forecast made in time, and live scoring drops that gameweek. Must come before any schedule.
3. **Make the API safe to expose:** a rate limit on `/optimize` (each call runs a solver and writes to the database), a check that says how old the predictions are (`/healthz` always answers ok), and a warning in the app when they are stale. Also cache `load_predictions()`, which is slower than the solve.
4. **Containers.** API and optimiser in one image, frontend, Postgres, and the weekly run. `NEXT_PUBLIC_API_URL` is built into the frontend, so an image fits one address only; a same-origin `/api` rewrite solves that and removes the need for CORS. dbt needs a profile in the repo that reads environment variables. Volumes for the database and `03-ml/artefacts`. After 1.
5. **Deploy and schedule** on one server, with the database moved by `pg_dump -Fc` and `pg_restore`. After 2, 3 and 4. Then add deployment to the README.
6. **Publish the accuracy:** an endpoint on `ml.gw_evaluation` and one figure in the About modal. After 2 and 3, and only once enough gameweeks are scored and the model holds up. Until then it would advertise a lead that is not proven.
7. Clean up old model files (344 MB in `03-ml/artefacts`), dumps and saved downloads. Nothing prunes them. Keep the production models and the ones to roll back to.
8. dbt `sources:` with freshness checks, so that a pipeline that has stopped gets noticed.

### 3. Model

1. **Judge new recipes on gameweeks after GW16 only.** `holdout_folds()` still returns the used ones, so change that first. Wait for about eight new gameweeks: with fewer there is no interval. `extra_trees` and `lean_blend` are the candidates.
2. Replace the forest at h1 before 2027/28. It still reads `team_id` and `opponent_team_id_*`, which mean other clubs every season. The 23-column recipes don't, but the gate refused them at h1.
3. **Start of a season, needed by August 2027.** There are no predictions before GW1 is finished, and GW2-3 are weak.
   - GW1: FPL's own `ep_next`, blended with a price and position baseline.
   - Last season's points, minutes and expected goals per player as features, joined on `opta_code`. Probably the biggest early gain. Promoted clubs and new signings have only price and position.
   - Blend model and prior over GW1-6. If that tests badly, a separate early-season model.
   - Test it on 2025/26 GW1-6 with everything later masked. Serving GW1 touches `03-ml/predict.py`, the optimiser's loader and the API queries together.
4. `ep_next` as a baseline in live scoring, once snapshots cover enough gameweeks.
5. Expected goals per player and match from Understat as new features.

### 4. Small fixes

- Sorting the player picker by price shows the price in the xP column.
- The pitch can still be edited by keyboard while the optimiser runs: the overlay stops only the mouse.
- Keyboard focus is lost after removing a player.
- `06-nextjs/SPEC.md` says that sold players appear faded in the results. They can't, because the new squad doesn't contain them. Fix the spec and drop the unused code.
- `04-optimizer/registry/logger.py` has its own 4 for a transfer hit instead of `hit_cost`.
- `actual_points` is filled once, so later corrections by FPL are missed, also with `evaluate.py --recompute`.
- The app shows expected points to one decimal, while the typical error is about 2 points. Show less precision, or say so.

Feature ideas for the app are in `06-nextjs/SPEC.md`.

## Open decisions

- **Scheduler:** the August idea was Airflow with one daily job. The weekly run is now a single command, so cron may be enough.
- **Import a squad by FPL team ID?** The biggest gain for anyone else, but it needs new endpoints.
- **How often to retrain?** The gate accepts a refresh only after eight finished gameweeks since the last one was trained.
- **Remove the old model files from git history?** `.git` is about 99 MB with them, but every commit hash of a public repo would change.
- **More training data** from older seasons in public datasets? Not checked whether they still cover recent seasons by gameweek.
