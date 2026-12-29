# FPL Gaffer

Predicts Fantasy Premier League points for the next three gameweeks, then picks the squad, captain and transfers that make the most of them, within the budget, the club limit and the cost of transfers.

```
FPL API -> 01-db -> Postgres -> 02-dbt -> 03-ml -> 04-optimizer <- 05-api <- 06-nextjs
           ingest               features   points    squad solver    FastAPI   web app
```

| Folder | What it does |
|---|---|
| `01-db` | Fetches the FPL API once and loads it in one transaction. Migrations live in `migrations/`. |
| `02-dbt` | Builds one row per player and gameweek: form, upcoming fixtures, targets. 34 data tests. |
| `03-ml` | One points model per horizon (one, two and three gameweeks ahead): training, evaluation, a promotion gate, a leaderboard and season replays. |
| `04-optimizer` | Integer program (PuLP, CBC): 15 players, a legal starting eleven, captain, transfer costs, chips. |
| `05-api` | `GET /gameweek/next`, `GET /players`, `GET /forecast`, `POST /optimize`, `GET /healthz`. |
| `06-nextjs` | The best squad for a budget, a table of all players, how it works, and transfers for your own team. See [`SPEC.md`](06-nextjs/SPEC.md). |

## How good is it?

A simulated manager follows the app through past gameweeks under the FPL rules. Every model is retrained for each gameweek on what was known then. FPL publishes the average score of all managers, so the two can be compared.

| Points per gameweek above the average manager | 2025/26, GW6-37 | 2026/27, GW2-16 | Both (95% interval) |
|---|---|---|---|
| In production | +2.3 | -0.3 | +1.5 (-1.4 to +4.5) |
| Picking on points in the last 3 gameweeks | -7.7 | -11.1 | -8.8 (-12.7 to -4.6) |

- **The app is far better than chasing recent form, and level with or slightly ahead of the average manager.** The lead is not proven: the interval includes 0.
- The replay has no chips and no injury news, which makes it harder than real life. It starts with a free choice of squad in mid-season, which makes it easier.
- Seven models are compared, among them a random forest, XGBoost, a linear model and mixes of them. They are close. Over both seasons no model beats production in points by more than chance, and their order changes with small changes to the rules.

Accuracy on 19 gameweeks kept apart while the models were designed (2025/26 GW32-37 and 2026/27 GW4-16), mean of the three horizons:

| | Ranking of active players (Spearman, higher is better) | Error (RMSE, lower is better) | Points per player of its best 11 |
|---|---|---|---|
| In production | 0.478 | 2.067 | 4.80 |
| Points in the last 3 gameweeks | 0.408 | 2.323 | 3.89 |

One gameweek ahead, ranking players by minutes in the last 3 gameweeks is nearly as good as the model (0.496 against 0.519), but its best 11 scores a point less per player.

All models: [`LEADERBOARD.md`](03-ml/evaluation/LEADERBOARD.md). Method, experiments and limits: [`RESULTS.md`](03-ml/evaluation/RESULTS.md).

## Set up

How to change the web app is in [`06-nextjs/README.md`](06-nextjs/README.md).

Needs Python 3.13, Postgres and [bun](https://bun.sh). On macOS, XGBoost also needs `brew install libomp`.

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -c constraints.txt
```

- `.env`: `database_url`, a SQLAlchemy URL for Postgres.
- `~/.dbt/profiles.yml`: a profile named `fpl_gaffer` for the same database.
- `06-nextjs/.env.local`: `NEXT_PUBLIC_API_URL`, for example `http://localhost:8000`.
- Optional, in the same file: `SITE_URL` (portfolio) and `CHESS_URL` (chess site). They are read when the app is built. In development they are `http://localhost:3000` and `http://localhost:3001`. In a production build they are `https://aamirbay.me` and `https://chess.aamirbay.me`.

For an empty database, create the tables once, then load the current season:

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

Then start the API and the app, each in its own terminal, and open `http://localhost:3002`:

```bash
cd 05-api && ../.venv/bin/python -m uvicorn main:app
```

```bash
cd 06-nextjs && bun install && bun dev
```

The chess site also uses port 8000. To run both, start the API with `--port 8010` and change `NEXT_PUBLIC_API_URL` to match.

## Transfers

The solver adds up the expected points of the gameweeks you plan for, weighted 1, 0.8 and 0.6. A transfer must bring more than 2 points over that period, and 4 more if it is not free. So "keep your squad" is a normal answer. Both numbers and the weights are in [`04-optimizer/config.yaml`](04-optimizer/config.yaml).

## Training and promotion

A recipe is one YAML file: algorithm, settings and columns. Training is separate from the weekly run and never changes what is served:

```bash
cd 03-ml && ../.venv/bin/python main.py --config config_linear_xgboost.yaml
```

```bash
cd 03-ml && ../.venv/bin/python promote.py --run-id <id>
```

`promote.py` compares the new model with the current one on the same gameweeks and promotes it only if fixed rules hold. The decision and its numbers are stored with the model. `--dry-run` only judges, `--rollback` goes back to an earlier model.

| Recipe | Model | Status |
|---|---|---|
| `config.yaml` | Random forest, 97 columns | In production for the next gameweek |
| `config_linear_xgboost.yaml` | Mean of a linear model and XGBoost, 23 columns | In production for two and three gameweeks ahead |
| `config_lean_blend.yaml` | Mean of boosting, a two-part model and a forest, 23 columns | Candidate, refused by the gate |

To rank all models, add an entry to `03-ml/evaluation/leaderboard.yaml` and run:

```bash
cd 03-ml && ../.venv/bin/python -m evaluation.leaderboard
```

`--final` adds the gameweeks kept apart and the season replays, and rewrites `LEADERBOARD.md`. Use it only for a finished design: a model tuned on those gameweeks can no longer be judged by them.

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
- No predictions before the first gameweek of a season is finished, and none for a signing who has not appeared in the data yet.
- Buying and selling prices are treated as equal; FPL keeps half of a player's profit.
- The bench is filled as cheaply as possible, so substitutes often do not play. In replays about half of the gameweeks had a starter who did not play.
- The captain is the starter with the highest prediction. Triple Captain changes the total shown, not the squad.
