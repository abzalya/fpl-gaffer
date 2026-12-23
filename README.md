# FPL Gaffer

Predicts Fantasy Premier League points for the next three gameweeks and picks the squad that makes the most of them, within the budget, the club limit and the cost of transfers.

```
FPL API -> 01-db -> Postgres -> 02-dbt -> 03-ml -> 04-optimizer <- 05-api <- 06-nextjs
           ingest               features   points    squad solver    FastAPI   web app
```

| Folder | What it does |
|---|---|
| `01-db` | Fetches the FPL API once and loads it in one transaction. Migrations live in `migrations/`. |
| `02-dbt` | Builds one row per player and gameweek: form, upcoming fixtures, targets. 34 data tests. |
| `03-ml` | Trains, evaluates, promotes and serves a points model per horizon (one, two and three gameweeks ahead). |
| `04-optimizer` | Integer program (PuLP, CBC): 15 players, a legal starting eleven, transfer costs, chips. |
| `05-api` | `GET /gameweek/next`, `GET /players`, `POST /optimize`, `GET /healthz`. |
| `06-nextjs` | Enter your squad, choose a horizon and a chip, see the transfers. See [`SPEC.md`](06-nextjs/SPEC.md). |

## Set up

Needs Python 3.13, Postgres and [bun](https://bun.sh). On macOS, XGBoost also needs `brew install libomp`.

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -c constraints.txt
```

- `.env`: `database_url`, a SQLAlchemy URL for Postgres.
- `~/.dbt/profiles.yml`: a profile named `fpl_gaffer` for the same database.
- `06-nextjs/.env.local`: `NEXT_PUBLIC_API_URL`, for example `http://localhost:8000`.

For an empty database, create the tables once, load the current season and train a first model:

```bash
(cd 01-db && ../.venv/bin/python db/init_db.py) && (cd 03-ml && ../.venv/bin/python db/init_schema.py) && (cd 04-optimizer && ../.venv/bin/python db/init_schema.py)
```

```bash
.venv/bin/python scripts/run_gameweek.py
```

The first run stops at its last step, because there is no model yet. Train and promote one (see below), then run `predict.py`. The pinned evaluation folds are in season 2025/26, so training needs that season in the database.

## Every gameweek

Run this after the last match of a gameweek is finished and before the next deadline:

```bash
.venv/bin/python scripts/run_gameweek.py
```

It backs the database up, applies migrations, ingests, builds and tests the features, scores the predictions of the finished gameweek and predicts the next three. It stops at the first step that fails. `--dry-run` shows the steps.

Then start the app:

```bash
cd 05-api && ../.venv/bin/python -m uvicorn main:app
```

```bash
cd 06-nextjs && bun install && bun dev
```

## Training and promotion

Training is separate from the weekly run and never changes what is served:

```bash
cd 03-ml && ../.venv/bin/python main.py
```

```bash
cd 03-ml && ../.venv/bin/python promote.py --run-id <id>
```

`promote.py` compares the new model with the current one on the same gameweeks and promotes it only if fixed rules hold. The decision and its numbers are stored with the model. A recipe is one YAML file: `config.yaml` is in production for the next gameweek and `config_linear_xgboost.yaml` for the two after it; `config_lean_blend.yaml` is a candidate.

## How good is it?

Measured on 19 gameweeks kept apart while the candidate was designed (2025/26 GW32-37 and 2026/27 GW4-16). Each model is refitted for every gameweek on what was known at the time, and every method knows about blanks and doubles.

| One gameweek ahead | Ranking of active players (Spearman) | Points per player of its best 11 | Mean error |
|---|---|---|---|
| Production model | 0.519 | 4.87 | 1.08 |
| Candidate `lean_blend` | 0.523 | 5.26 | 1.05 |
| Minutes in the last 3 gameweeks | 0.496 | 3.92 | |
| Points in the last 3 gameweeks | 0.446 | 4.19 | 1.14 |

- The model picks a better eleven than recent minutes do, by 0.7 to 1.0 points per player one gameweek ahead.
- For ranking active players, recent minutes are nearly as good. The model's lead is not proven: on the 20 design gameweeks the two were equal.
- Over all players, including those who do not play, recent form ranks better than the model.
- The candidate has a clearly lower error, but its ranking gain is within the noise, so the gate refused it.

### Against the average manager

A simulated manager follows the app through past gameweeks under the FPL rules, without chips or injury news. FPL publishes the average score of all managers for each gameweek.

| Points per gameweek above the average manager | 2025/26, GW6-37 | 2026/27, GW2-16 | Both |
|---|---|---|---|
| In production | +3.7 | -1.4 | +2.1 (-1.0 to +5.3) |
| `config.yaml` at every horizon | +3.9 | -1.0 | +2.3 (-0.6 to +5.2) |
| `linear_xgboost` at every horizon | +3.9 | +1.7 | +3.2 (+0.8 to +5.6) |
| Points in the last 3 gameweeks | -9.5 | -13.0 | -10.6 (-14.8 to -6.0) |

The brackets are 95% intervals. The differences between the first three rows are within chance. All models are ranked in [`03-ml/evaluation/LEADERBOARD.md`](03-ml/evaluation/LEADERBOARD.md); `python -m evaluation.leaderboard` reruns the ranking.

Every number, the pinned folds and the rules are in [`03-ml/evaluation/RESULTS.md`](03-ml/evaluation/RESULTS.md). To score a recipe yourself:

```bash
cd 03-ml && ../.venv/bin/python -m evaluation.run --recipe lean_blend=config_lean_blend.yaml
```

## Tests

```bash
scripts/run_tests.sh
```

```bash
cd 02-dbt && ../.venv/bin/python -m dbt.cli.main test
```

```bash
cd 06-nextjs && bun run lint && bun run build
```

## Known limits

- One user on one machine: the API has no login and no rate limit.
- No predictions before the first gameweek of a season, and none for a signing who has not appeared in the data yet.
- Buying and selling prices are treated as equal; FPL keeps half of a player's profit.
- The captain is the starter with the highest prediction. Triple Captain changes the total shown, not the squad.
