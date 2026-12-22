# Score the stored predictions of every finished gameweek against naive baselines.
#
# Usage:
#   python evaluate.py               # score what has not been scored yet
#   python evaluate.py --recompute   # score every finished gameweek again
#
# Fills ml.predictions.actual_points, stores one row per (season, gameweek, horizon,
# name) in ml.gw_evaluation and prints the summary, all in one transaction.
# A gameweek predicted after its deadline is stored with before_deadline = false and
# left out of the summary.
# Exit codes: 0 success (also when there is nothing to score); 1 failure.

import argparse
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import exc, inspect, text

sys.path.insert(0, str(Path(__file__).parent))

from evaluation.metrics import score_predictions
from evaluation.panel import build_panel, load_history, load_positions
from serving.rules import fixture_multiplier

MODEL = "model"
# Naive baselines get the fixture rule, so they know about blanks and doubles as the served model does.
NAIVE = ["pts_rolling_3", "minutes_rolling_3", "ict_index_rolling_3"]
BASELINES = [f"{name}+rule" for name in NAIVE]
NOT_POINTS = {"minutes_rolling_3+rule", "ict_index_rolling_3+rule"}   # no mae: not on the points scale
METRICS = ["n", "n_active", "spearman_active", "spearman_all", "top11", "top20", "mae"]
MIN_GAMEWEEKS = 8
GROUP_KEYS = ["season_id", "gameweek_id", "horizon"]

# Gameweeks with no history rows were never ingested: their actual_points stay NULL.
FILL_ACTUALS_SQL = """
    UPDATE ml.predictions AS p
    SET actual_points = COALESCE((
        SELECT SUM(h.total_points) FROM archive.player_gw_history h
        WHERE h.opta_code = p.opta_code AND h.season_id = p.season_id
          AND h.gameweek_id = p.predicted_gameweek_id
    ), 0)
    WHERE p.actual_points IS NULL
      AND EXISTS (
        SELECT 1 FROM archive.gameweeks g
        WHERE g.season_id = p.season_id AND g.gameweek_id = p.predicted_gameweek_id
          AND g.finished
      )
      AND EXISTS (
        SELECT 1 FROM archive.player_gw_history h
        WHERE h.season_id = p.season_id AND h.gameweek_id = p.predicted_gameweek_id
      )
"""

GROUPS_SQL = """
    SELECT p.season_id, p.predicted_gameweek_id AS gameweek_id, p.horizon, g.deadline_time
    FROM ml.predictions p
    JOIN archive.gameweeks g
      ON g.season_id = p.season_id AND g.gameweek_id = p.predicted_gameweek_id
    WHERE g.finished
    GROUP BY p.season_id, p.predicted_gameweek_id, p.horizon, g.deadline_time
    HAVING COUNT(*) = COUNT(p.actual_points)
    ORDER BY p.season_id, p.predicted_gameweek_id, p.horizon
"""

PREDICTIONS_SQL = """
    SELECT opta_code, predicted_points, predicted_at, run_id
    FROM ml.predictions
    WHERE season_id = :season_id AND predicted_gameweek_id = :gameweek_id AND horizon = :horizon
"""

_COLUMNS = GROUP_KEYS + ["name", "run_id", "before_deadline"] + METRICS
UPSERT_SQL = f"""
    INSERT INTO ml.gw_evaluation ({", ".join(_COLUMNS)})
    VALUES ({", ".join(":" + c for c in _COLUMNS)})
    ON CONFLICT (season_id, gameweek_id, horizon, name) DO UPDATE SET
        {", ".join(f"{c} = excluded.{c}" for c in _COLUMNS[4:])},
        evaluated_at = CURRENT_TIMESTAMP
"""


class EvaluationError(RuntimeError):
    """An expected reason why predictions cannot be scored."""


# --- pure -------------------------------------------------------------------

def before_deadline(predicted_at: pd.Series, deadline) -> bool:
    """True if every prediction was made at or before the deadline. Unknown deadline: False."""
    if deadline is None or pd.isna(deadline):
        return False
    return bool((pd.to_datetime(predicted_at, utc=True) <= pd.to_datetime(deadline, utc=True)).all())


def pending_groups(groups: list[tuple], scored: set, recompute: bool) -> list[tuple]:
    """Groups still to score. A group is (season_id, gameweek_id, horizon, deadline)."""
    return [g for g in groups if recompute or tuple(g[:3]) not in scored]


def score_group(panel: pd.DataFrame, predictions: pd.DataFrame) -> tuple[dict, int]:
    """({name: metrics}, panel players without a stored prediction) for one fold.

    The model and the baselines are scored on the same players: the panel's.
    A player without a stored prediction counts as 0.
    """
    points = predictions.set_index("opta_code")["predicted_points"].astype(float)
    model = panel["opta_code"].map(points)
    missing = int(model.isna().sum())
    multiplier = fixture_multiplier(panel["fixture_count"])
    panel = panel.assign(
        **{MODEL: model.fillna(0.0).astype(float)},
        **{f"{name}+rule": panel[name] * multiplier for name in NAIVE},
    )

    scores = {}
    for name in [MODEL] + BASELINES:
        row = score_predictions(panel, name).iloc[0]
        scores[name] = {
            metric: int(row[metric]) if metric in ("n", "n_active") else float(row[metric])
            for metric in METRICS
        }
        if name in NOT_POINTS:
            scores[name]["mae"] = None
    return scores, missing


def evaluation_rows(group: tuple, scores: dict, run_id, in_time: bool) -> list[dict]:
    """ml.gw_evaluation rows of one group; run_id and before_deadline are the model's only."""
    season, gameweek, horizon = (int(value) for value in group[:3])
    return [
        {
            "season_id": season, "gameweek_id": gameweek, "horizon": horizon, "name": name,
            "run_id": run_id if name == MODEL else None,
            "before_deadline": in_time if name == MODEL else None,
            **metrics,
        }
        for name, metrics in scores.items()
    ]


def summary(rows: pd.DataFrame) -> str:
    """Per-gameweek table and per-horizon means of the gameweeks predicted in time."""
    model = rows[rows["name"] == MODEL].sort_values(GROUP_KEYS)
    by_name = {
        name: rows[rows["name"] == name].set_index(GROUP_KEYS) for name in [MODEL] + BASELINES
    }
    short = dict(zip([MODEL] + BASELINES, ["model", "pts3+r", "min3+r", "ict3+r"]))
    columns = [("spearman_active", name) for name in [MODEL] + BASELINES]
    columns += [("top11", MODEL), ("top11", "pts_rolling_3+rule")]
    labels = [f"{'rho' if m == 'spearman_active' else m} {short[n]}" for m, n in columns]

    def values(key):
        return [float(by_name[name].loc[key, metric]) for metric, name in columns]

    def line(first, cells):
        return f"{first:<14}" + "".join(f"{cell:>13}" for cell in cells)

    in_time, late = [], []
    for row in model.itertuples():
        key = (row.season_id, row.gameweek_id, row.horizon)
        (in_time if row.before_deadline is True or row.before_deadline == 1 else late).append(key)

    out = ["Gameweeks predicted before the deadline (rho = Spearman over active players; "
           "+r = baseline with the fixture rule):",
           line("season  gw  h", labels)]
    for key in in_time:
        season, gameweek, horizon = key
        out.append(line(f"{season:>6}{gameweek:>4}{horizon:>3}",
                        [f"{v:.4f}" for v in values(key)]))
    if late:
        listed = ", ".join(f"season {s} GW{g} h{h}" for s, g, h in late)
        out.append(f"Left out, predicted after the deadline ({len(late)}): {listed}")

    out += ["", "Means over the gameweeks predicted in time:", line("horizon", labels)]
    for horizon in sorted(model["horizon"].unique()):
        keys = [key for key in in_time if key[2] == horizon]
        if keys:
            means = pd.DataFrame([values(key) for key in keys]).mean()
            cells = [f"{v:.4f}" for v in means]
        else:
            cells = ["-"] * len(columns)
        note = "  too few gameweeks to conclude" if len(keys) < MIN_GAMEWEEKS else ""
        out.append(line(f"h{horizon}", cells) + f"  gameweeks: {len(keys)}{note}")
    return "\n".join(out)


# --- database ---------------------------------------------------------------

def check_tables(conn) -> None:
    if not inspect(conn).has_table("gw_evaluation", schema="ml"):
        raise EvaluationError("Table ml.gw_evaluation is missing: run 01-db/migrate.py first")
    if not inspect(conn).has_table("predictions", schema="ml"):
        raise EvaluationError("Table ml.predictions is missing: run 03-ml/db/init_schema.py first")


def fill_actuals(conn) -> int:
    return conn.execute(text(FILL_ACTUALS_SQL)).rowcount


def load_groups(conn) -> list[tuple]:
    return [tuple(row) for row in conn.execute(text(GROUPS_SQL))]


def load_scored(conn) -> set:
    query = text("SELECT season_id, gameweek_id, horizon FROM ml.gw_evaluation WHERE name = :name")
    return {tuple(row) for row in conn.execute(query, {"name": MODEL})}


def load_predictions(conn, group: tuple) -> pd.DataFrame:
    params = dict(zip(GROUP_KEYS, group[:3]))
    return pd.read_sql(text(PREDICTIONS_SQL), conn, params=params)


def store(conn, rows: list[dict]) -> None:
    conn.execute(text(UPSERT_SQL), rows)


def load_evaluation(conn) -> pd.DataFrame:
    return pd.read_sql(text("SELECT * FROM ml.gw_evaluation"), conn)


# --- run --------------------------------------------------------------------

def score_pending(conn, recompute: bool = False) -> int:
    """Score and store every pending group. Returns the number of groups."""
    groups = pending_groups(load_groups(conn), load_scored(conn), recompute)
    if not groups:
        return 0

    history = load_history(conn)
    positions = load_positions(conn)
    for group in groups:
        season, gameweek, horizon, deadline = group
        label = f"season {season} GW{gameweek} h{horizon}"
        try:
            panel = build_panel(history, positions, horizon, [(season, gameweek)])
        except ValueError as error:
            raise EvaluationError(f"{label}: {error}") from error
        predictions = load_predictions(conn, group)
        scores, missing = score_group(panel, predictions)
        in_time = before_deadline(predictions["predicted_at"], deadline)
        run_id = predictions.sort_values("predicted_at")["run_id"].iloc[-1]
        store(conn, evaluation_rows(group, scores, run_id, in_time))
        print(f"Scored {label}: {len(panel)} players, {missing} without a stored prediction (count as 0)"
              + ("" if in_time else ", predicted after the deadline"))
    return len(groups)


def run(conn, recompute: bool = False) -> None:
    check_tables(conn)
    print(f"actual_points filled for {fill_actuals(conn)} predictions.")
    if not score_pending(conn, recompute):
        print("Nothing new to score.")
    rows = load_evaluation(conn)
    if not rows.empty:
        print()
        print(summary(rows))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FPL Gaffer — Score past predictions")
    parser.add_argument("--recompute", action="store_true", help="score every finished gameweek again")
    args = parser.parse_args(argv)

    # The messages of database errors can name the user or the URL: print none of them.
    try:
        from db.engine import engine
    except (exc.ArgumentError, AttributeError, ValueError):
        print("Error: database_url is not set or cannot be parsed", file=sys.stderr)
        return 1

    try:
        with engine.begin() as conn:
            run(conn, args.recompute)
    except EvaluationError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except exc.OperationalError:
        print("Error: cannot connect to the database (check that Postgres is running and database_url)",
              file=sys.stderr)
        return 1
    except exc.ProgrammingError as error:
        reason = str(error.orig).splitlines()[0]
        print(f"Error: database query failed: {reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
