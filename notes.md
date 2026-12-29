# Notes

What was done and why, newest first. Methods and full tables are in [`RESULTS.md`](03-ml/evaluation/RESULTS.md) and [`LEADERBOARD.md`](03-ml/evaluation/LEADERBOARD.md). Decisions and their reversals are at the end.

## Log

### 2026-12-29: My team stays

- "My team" stays as the fourth tab, with the full planner.
- The links go to `https://aamirbay.me` and `https://chess.aamirbay.me` in a production build. The app itself will be at `https://fpl.aamirbay.me`.
- `06-nextjs/README.md` is the guide to the web app.

### 2026-12-26: the web app follows my identity

- Commit before the change: `6bab1c695ec8acb6610ac135f238bcb824d7b39c`.
- New tabs Squad, All players and How it works. The old app is the fourth tab, My team, with the same steps.
- `POST /optimize` takes `excluded_players` and `budget`. `GET /forecast` gives the date of the forecast. The app uses port 3002.
- This ends three decisions below: inline styles, the theme object, and desktop only.
- Open points are in `PLANS.md`, under Small fixes and Open decisions.

### 2026-12-24: notes moved into the repo

This file, `CLAUDE.md` and `PLANS.md` replace the notes and plans that were kept outside git.

### 2026-12-23: transfer charge, README, cleanup

- The solver treated a free transfer as costing nothing and used one every week. Now every transfer must bring more than 2 expected points (`transfer_cost`). In replays paid transfers fell from 0.22 to 0.01 a gameweek.
- **It saves transfers, it is not shown to win points:** -0.6 a gameweek [-2.0, +0.7]. The app now says when to keep the squad.
- README rewritten around what the app does. Stale notes and unused files removed, old worktrees, merged branches and scratch databases deleted.
- The 19 model files that git used to track are still on disk. Checking out a commit before `dc8ddff` and coming back deletes them.

### 2026-12-23: promotion of `linear_xgboost`, and how far ahead to plan

What serves now, and how to go back:

| Horizon | Run | Recipe | Before |
|---|---|---|---|
| h1 | `dbdb484f` | `config.yaml`, random forest | `e9866981` (May) |
| h2, h3 | `2ee7ee96` | `config_linear_xgboost.yaml` | `e9866981` (May) |

`cd 03-ml && ../.venv/bin/python promote.py --rollback --run-id e9866981 --horizon 2` (and 3). The dump from just before is `backups/fpl_gaffer_20261223_153705.dump`, local only.

- The gate refuses `linear_xgboost` at h1, so the forest stays there.
- `predict.py` was not run after the promotion. The stored h2 and h3 predictions for GW17-19 still come from the May model until the next weekly run.
- Planning ahead was right with the random forest: two or three gameweeks scored about 3 points a gameweek more than one. With `linear_xgboost` it made no measurable difference. It never limited transfers, which led to the charge above.
- The promoted combination is not better in points than the old one: -0.3 [-2.3, +2.0] at horizon 2. The gate promotes on ranking and error, not on points.

### 2026-12-23: ranking the models, replaying seasons

- Compared ten model types on the same folds. They are close. XGBoost alone was not the best; its mean with a linear model was slightly better.
- One-hot club, position or status: no measurable gain for trees. Fewer columns helped more, 23 instead of 97.
- Built a replay: a simulated manager follows the app under FPL rules and is compared with the average manager. After the transfer charge, production is at +1.5 points a gameweek [-1.4, +4.5] over both seasons, and picking on recent form at -8.8.
- **So the app is far better than chasing form, and not proven to beat the average manager.** No model beats production in points by more than chance, and the order changed when only the transfer rule changed.
- About half of the replayed gameweeks had a starter who did not play, and only about one of four substitutes did. Injury news and a better bench look more promising than another algorithm.
- The holdout (2025/26 GW32-37, 2026/27 GW4-16) is now used for every model on the leaderboard.

### 2026-12-22 and 23: review of the whole pipeline, season 2026/27 loaded

25 commits, `cb2e4d1` to `ec9ebc6`. The three big problems from August and November (season rollover, wrong training table, no measuring stick) are fixed.

- **Ingest:** a new season loads beside the old one. The download is saved, then loaded in one transaction. A failed player stops the run instead of being skipped. The season comes from the API, no longer from `.env`.
- **Features:** one row per player and gameweek. Before, 409 double-gameweek rows were duplicated, blanks took a later week's points instead of 0, and position was missing on 68.8% of rows. The models are plain tables now; an incremental run that changed nothing took 153 s.
- **Serving:** a blank gives 0, a double 1.8, players who left get 0, chance of playing scales the next gameweek only. Model files are found by name, not by an absolute path.
- **Training:** h2 and h3 had labels from after the prediction date. Fixed. `main.py` no longer promotes; only `promote.py` does, through a gate with rules fixed beforehand.
- **Solver:** always a legal eleven. Bench Boost now pays for transfers; before, it proposed 11 transfers and 10 hits because they were free. The captain is the best starter for the next gameweek.
- **API and app:** bad input and failures give clear errors with a retry. Only 0 or 15 players can be submitted, injured players can be picked, squad entry works by keyboard.
- **Operations:** `scripts/run_gameweek.py` is the weekly run. `evaluate.py` fills in actual points and scores past predictions. Pinned dependencies, 34 dbt tests, and Python tests for every stage (none before).

What it showed about the model:

- **The fixture rule is the whole ranking gain.** "Blank = 0, double x1.8" adds about 0.02 Spearman among active players at every horizon. An apparent gain of a new model over raw production came from one gameweek, GW31 with its blanks.
- **The August result "loses to one column" was mostly ties.** About half the pool never plays. A raw column gives them all exactly 0, a model gives 0.01 or 0.02. Among players with recent minutes the model beats `pts_rolling_3` by 0.093 [0.052, 0.137] and is level with `minutes_rolling_3`, +0.026 [-0.008, 0.065].
- **Over all players, recent form still ranks better than the model**, at every horizon.
- Real forecasts from last season, made before the fixture rule, ranked worse than recent minutes with the rule: h1 0.478 against 0.541. Only 3 to 5 gameweeks per horizon.
- `lean_blend`, the first new model, was refused at every horizon: lower error, but the ranking gain was not certain. With all players as the main measure instead of active ones it would have passed. The choice was fixed before any candidate was built.
- `config.yaml` retrained on both seasons was promoted at h1 and refused at h2 and h3 for a higher error.

Tried and dropped:

- Captain or Triple Captain inside the objective: 0.00 points gained over four gameweeks.
- Defensive contribution, ownership and transfers as features: every interval contains 0. `starts_*` adds nothing. Dropping the 3-week windows costs 0.012 to 0.021.
- Fixed team strengths gain 0.015 at h1, but the only stored values are from GW37, so they look ahead. Rolling expected goals of the opponent are used instead.
- A learned double-gameweek effect: only 79 double rows before the holdout, too few. The measured ratio is 1.90 [1.63, 2.16], so the 1.8 rule stands.
- A separate early-season model: from GW4 a model trained only on the weeks so far already matches or beats recent points. GW2-3 are poor for everything.

Live run: rehearsed on a copy, then the first ingest of 2026/27 (GW1-16, 686 players), training, gate and predictions for GW17-19. 63 squads built through the API were all legal. The local server had no `postgres` database, so scratch copies were created through `template1`.

The message of `023ea37` says that loosening any gate threshold breaks a test. That was not true for the main rule until the next commit, `3aea5e6`.

### 2026-11-15: read-only audit

- Nothing had run since May, and nothing could: the virtualenv scripts and all 23 stored model paths pointed at a renamed folder. The new season was eleven gameweeks old and not ingested.
- New findings beyond August: missing positions, duplicated double gameweeks, late labels for h2 and h3, promotion without any check, `package.json` hidden by the `*.json` ignore rule.
- Scored the real stored predictions over six gameweeks: the forest had the lowest error (1.003) and the best top eleven (4.99 points per player), but ranked behind `minutes_rolling_3` (0.700 against 0.727), and far behind for goalkeepers.
- Wrote 27 work steps. Most were done in December, the rest is in `PLANS.md`.

### 2026-08-07: cold restart after three months, audit and benchmark

**The model loses to a single column of its own feature table.** h1, 10 walk-forward folds (2025/26 GW27-36), production settings:

| Predictor | Spearman | Top 20 | Points of predicted XI | MAE | Highest prediction |
|---|---|---|---|---|---|
| `minutes_rolling_3` alone | **0.748** | 0.095 | 3.67 | | |
| `ict_index_rolling_3` alone | 0.742 | 0.120 | 4.20 | 1.051 | 13.79 |
| `pts_rolling_3` alone | 0.735 | 0.100 | 3.44 | 1.005 | 11.83 |
| Random forest, 97 features | 0.712 | 0.110 | 4.12 | 0.957 | 5.98 |
| Random forest with bonus/BPS | 0.711 | 0.115 | **4.27** | 0.957 | 6.02 |
| FPL's own `ep_next` | 0.651 | 0.117 | 3.93 | 1.105 | 15.36 |
| `now_cost` (price) alone | 0.392 | 0.115 | 3.35 | | |

Read it fairly: Spearman over all 800 or so players mostly measures who plays and who doesn't, which minutes do trivially. But `ict_index_rolling_3`, one column and no model, also picks a better XI. For now the whole pipeline buys nothing over one column. Three dead features are a plausible cause, so this is "not earning its keep yet", not "ML can't work here".

**Feature count doesn't matter.** 8 folds (GW29-36), the same for every row:

| Variant | Features | Spearman | Top 20 | XI points | Fit time |
|---|---|---|---|---|---|
| `minutes_rolling_3` | 1 | **0.747** | 0.119 | 3.36 | 0 s |
| `ict_index_rolling_3` | 1 | 0.743 | **0.144** | 4.26 | 0 s |
| Random forest, production | 97 | 0.710 | 0.131 | 4.44 | 32.6 s |
| With bonus/BPS | 103 | 0.710 | 0.119 | 4.43 | 50.4 s |
| Without team ids, with bonus | 96 | 0.709 | 0.119 | 4.30 | 31.6 s |
| Top 25 by importance | 31 | 0.701 | 0.119 | 4.12 | 16.8 s |
| Top 12 by importance | 18 | 0.701 | 0.113 | 4.67 | 9.1 s |
| Hand-picked lean | 10 | 0.703 | 0.138 | 4.11 | 4.3 s |

- Conclusion at the time: the forest with squared error on a target full of zeros is the limit, not the features. **December disagreed in part:** ten model types came out close together, and the ties explained most of the gap.
- With 8 folds, XI differences under about 0.5 are noise. Stop reading single-run deltas as signal.
- The model was one feature wide: `minutes` had 44.6% of the importance, and 58 of 97 features less than 0.5% each.
- `fixture_count_h*` was 1 on every row, with importance exactly 0, so the double and blank gameweek work from May never reached the model. `status`, `chance_of_playing` and `fixture_difficulty` were 71%, 78.5% and 96.7% empty in training but filled when predicting.
- Predictions were flat: at most 5.95 for GW38, while real hauls are 12 to 20.
- `predict.py` was broken by absolute model paths after a folder rename.
- Three traps waiting for the new season: dbt would load zero rows without an error, two current seasons would break the API, and future fixtures had no season.
- The solver had fielded two goalkeepers in two saved runs of 2026-04-07, and its minimums (3 midfielders, 2 forwards) barred legal formations such as 4-5-1. There were no tests at all, and the dbt tests had never been run.

### 2026-02 to 05: first version

- 2026-05-21: last training of that season. Random forest, MAE 1.00 / 1.06 / 1.09, R² 0.32 / 0.29 / 0.27 for h1 / h2 / h3.
- 2026-05-08: double and blank gameweeks in database, features and app. The `fixture_agg` step fixed a real duplicate-row bug. The API returns the fixtures of each gameweek, the app stacks them and marks blanks. GW36 predictions.
- 2026-05-02: full redesign of the app (Wax Room theme), About modal.
- 2026-04-02 to 09: API client, optimise form, result view, summary component.
- 2026-03-28: API finished as a prototype. The contract, four endpoints, had been fixed on 03-26.
- 2026-03-24: in blank GW31 the players of Arsenal, Man City, Wolves and Crystal Palace got no predictions. Their prices were then missing from the budget (58m instead of about 83m) and the solver called the squad infeasible. Three causes in three places: a global `MAX(gameweek_id)` in the loader, the gameweek tag when saving, and the solver's filter. All fixed.
- 2026-03-23: `select_squad` became a proper function, chips went into the objective.
- 2026-03-19: optimiser became stage 04, its schema designed.
- 2026-03-18: first draft of `03-ml`: walk-forward random forest, registry, model files.
- 2026-03-03: dbt used the gameweek of the fetch instead of the fixture's. Fixed.
- 2026-02-27: feature table built. An ambiguous `opta_code` and an edge case in 2 rows fixed.
- 2026-02-24: first clean dbt run, 20,704 rows.
- 2026-02-22: archive schema complete. The fetch got a limit of 20 parallel requests and retries.
- 2026-02-21: repo split into numbered stages, optimiser moved in.
- 2026-02-17: started, with the optimiser on made-up data.

## Decisions and reversals

Newest first. Reversed ones stay, because the reasoning is what needed correcting. Those that bind today are in `CLAUDE.md`.

- **2026-12-23: bonus and BPS stay out after all.** Not as leakage, but because they add nothing at h1 and h2, cost 0.014 at h3 [0.005, 0.024], and FPL changed the BPS formula for 2026/27.
  - *2026-08-07:* the original exclusion as leakage was a misdiagnosis. The bonus of gameweek N is known when N+1 is predicted. A first test showed +0.15 XI points, a second set of folds showed nothing (4.43 against 4.44), so I took the claim back the same day: not leakage, and no gain either.
- **2026-12-23: SQL migrations** in `01-db/migrations` instead of Alembic, which was installed but never used.
- **2026-08-07: double and blank gameweeks need a hard rule**, 0 for a blank and about 1.8 for a double, not 2, because of rotation. Built in December.
  - *Reversed from May:* `fixture_count` as a learned feature, "let the model figure it out". It was constant in training, so no tree could split on it.
- **2026-08-07: don't one-hot `team_id`, drop it.** The number means another club every season, one-hot would bake that in. Team identity stands for strength, and strength can be a feature of its own. Importance was 0.005. The 23-column recipes follow this; the forest at h1 still has the ids.
- **2026-03-24: predict from each player's latest row**, so that blanks don't drop players. Replaced in December: every player has a row for every finished gameweek.
- **Transfer hits as a penalty of 4 in the objective, not a hard limit.** Lets the solver take a hit when it is worth it, as in FPL.
- **Horizon weights 1.0 / 0.8 / 0.6.** Predictions further out are less reliable.
- **One number per double gameweek, not one per match.** Splitting needs training data per fixture, another table and solver changes. Not worth it.
- **`/players` returns every player in one go**, about 840 rows then, and the app filters. It also fills in the details of the `/optimize` answer, which can therefore stay small.
- **Optimiser imported into the API, not a service.** It solves in under a second, so no job queue. The `sys.path` line this needs is the ugliest thing in the code base, and it means both must ship in one image.
- **Inline styles and a theme object, desktop only for now.** No CSS framework beyond Tailwind's reset.
- **One model per horizon** instead of one with several outputs. Easier to reason about, each with its own metrics and production flag, for three times the training time.
- **Walk-forward validation.** Ordinary k-fold would leak the future into the past.
- **Model registry in Postgres, files on disk, full config stored per run**, so that any model can be reproduced. One production model per horizon.
- **Algorithms behind a registry**, so a new one is a module and an entry.
- **Five schemas** (`public`, `archive`, `processed`, `ml`, `optimizer`). The database, not a convention, keeps raw and derived apart.
- **Raw JSON beside the cleaned columns.** A schema mistake can be repaired without fetching again. Costs disk, worth it.
- **`opta_code` as the player key.** FPL reassigns `player_id` every season.
- **The aim:** a tool I use every week, and a project that works in the real world. The best proof would be a live "model against the average manager" figure, not a backtest.
