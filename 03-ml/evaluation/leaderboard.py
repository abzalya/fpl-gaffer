"""Rank the models: accuracy on the pinned folds, and points against the average manager.

Run from 03-ml:
  python -m evaluation.leaderboard              selection folds only, printed
  python -m evaluation.leaderboard --final      adds the holdout folds and the season
                                                replays, and writes LEADERBOARD.md

The models are listed in leaderboard.yaml; `current` is the production recipe and `form`
is a player's points per match over the last 3 gameweeks. All get the fixture rule.
"""

import argparse
from pathlib import Path

import pandas as pd
import yaml
from joblib import Parallel, delayed

from evaluation import refit
from evaluation.compare import FOLD_KEYS, bootstrap_ci, paired
from evaluation.folds import SELECTION, holdout_folds
from evaluation.metrics import score_predictions
from evaluation.panel import build_panel, load_completed, load_history, load_positions
from evaluation.run import attach, markdown
from evaluation.season import replay
from serving.rules import fixture_multiplier

HERE = Path(__file__).parent
MODELS_PATH = HERE / "leaderboard.yaml"
OUTPUT_PATH = HERE / "LEADERBOARD.md"
REPLAY_DIR = HERE / "predictions"

HORIZONS = [1, 2, 3]
CURRENT, FORM = "current", "form"
METRICS = ["spearman_active", "rmse", "mae", "top11"]

REPLAY_HORIZONS = [1, 2]  # the app's default horizon is 2
# First gameweeks of the simulated managers. Season 25 has no season before it to train on.
REPLAY_STARTS = {25: [6, 8, 10, 12, 14], 26: [2, 3, 4, 5, 6]}
WORKERS = 8


# --- models ------------------------------------------------------------------

def load_models(path: Path = MODELS_PATH) -> tuple[dict, str]:
    """({name: config}, name of the proposed model)."""
    listing = yaml.safe_load(path.read_text())
    configs = {}
    for name, entry in listing["models"].items():
        if name in (CURRENT, FORM):
            raise ValueError(f"{name!r} is reserved")
        config = yaml.safe_load((HERE.parent / entry["config"]).read_text())
        if "hyperparameters" in entry:
            config["model"]["hyperparameters"] = entry["hyperparameters"]
        configs[name] = config
    if listing["proposed"] not in configs:
        raise ValueError(f"Proposed model {listing['proposed']!r} is not listed")
    return configs, listing["proposed"]


def predict_all(engine, configs: dict, horizon: int, folds) -> dict[str, pd.DataFrame]:
    """{name: per-match predictions}, without `form`."""
    columns = list(refit.load_table(engine).columns)
    recipes = [{**refit.production_recipe(engine, horizon), "name": CURRENT}]
    recipes += [refit.config_recipe(n, c, columns, horizon) for n, c in configs.items()]
    return {r["name"]: refit.predict(engine, r, horizon, folds) for r in recipes}


# --- accuracy ----------------------------------------------------------------

def score_models(panel: pd.DataFrame, predictions: dict, horizon: int) -> dict[str, pd.DataFrame]:
    """{name: metrics per fold}, `form` included, with the fixture rule."""
    multiplier = fixture_multiplier(panel["fixture_count"])
    columns = {FORM: panel["pts_rolling_3"]}
    for name, frame in predictions.items():
        columns[name] = attach(panel, frame, name, horizon)[name].to_numpy()
    ruled = panel.assign(**{name: values * multiplier for name, values in columns.items()})
    return {name: score_predictions(ruled, name) for name in columns}


def average_horizons(tables: list[pd.DataFrame]) -> pd.DataFrame:
    """Mean of each metric over the horizons, per fold."""
    return pd.concat(tables).groupby(FOLD_KEYS, as_index=False)[METRICS].mean()


def rank(scores: dict[str, pd.DataFrame]) -> list[str]:
    """Best first: highest Spearman, then lowest RMSE."""
    return sorted(scores, key=lambda n: (-scores[n]["spearman_active"].mean(),
                                         scores[n]["rmse"].mean()))


def interval(mean: float, low: float, high: float, digits: int = 3) -> str:
    star = "*" if low > 0 or high < 0 else ""
    return f"{mean:+.{digits}f} [{low:+.{digits}f}, {high:+.{digits}f}]{star}"


def accuracy_table(scores: dict[str, pd.DataFrame]) -> str:
    rows = []
    for place, name in enumerate(rank(scores), 1):
        table = scores[name]
        cells = [str(place), name, *(f"{table[m].mean():.3f}" for m in METRICS)]
        if name == CURRENT:
            cells += ["", ""]
        else:
            deltas = paired(table, scores[CURRENT], ["spearman_active", "rmse"])
            cells += [interval(d["mean"], d["low"], d["high"]) for d in deltas.values()]
        rows.append(cells)
    return markdown(["#", "model", "Spearman", "RMSE", "MAE", "top 11 points",
                     "Spearman vs current", "RMSE vs current"], rows)


# --- season replays ----------------------------------------------------------

def replay_inputs(features: pd.DataFrame, history: pd.DataFrame, season: int):
    """(features, prices, results) of one season for season.replay."""
    history = history[history["season_id"] == season]
    prices = history.sort_values("fixture_id").groupby(
        ["opta_code", "gameweek_id"], as_index=False)["value"].last()
    prices = prices.rename(columns={"value": "price"}).astype({"price": int})
    results = history.groupby(["gameweek_id", "opta_code"]).agg(
        points=("total_points", "sum"), minutes=("minutes", "sum"))
    columns = ["opta_code", "gameweek_id", "element_type", "team_id", "pts_rolling_3",
               *(f"fixture_count_h{h}" for h in REPLAY_HORIZONS)]
    return features.loc[features["season_id"] == season, columns], prices, results


def expected_points(features: pd.DataFrame, predictions: dict | None, weeks) -> dict:
    """{gameweek: {horizon: expected points by opta_code}} with the fixture rule.

    features are one season's; predictions are {horizon: per-match predictions}, None for form.
    """
    result = {}
    for gameweek in weeks:
        known = features[features["gameweek_id"] == gameweek - 1].set_index("opta_code")
        result[gameweek] = {}
        for horizon in REPLAY_HORIZONS:
            if predictions is None:
                per_match = known["pts_rolling_3"].astype(float)
            else:
                frame = predictions[horizon]
                target = frame[frame["target_gw"] == gameweek + horizon - 1]
                per_match = target.set_index("opta_code")["predicted_points"]
            multiplier = fixture_multiplier(known[f"fixture_count_h{horizon}"])
            result[gameweek][horizon] = per_match.reindex(known.index).fillna(0.0) * multiplier
    return result


def replay_season(engine, configs: dict, season: int, last: int, features, history) -> pd.DataFrame:
    """One row per model, first gameweek of the manager and gameweek."""
    starts = REPLAY_STARTS[season]
    weeks = range(starts[0], last + 1)
    inputs = replay_inputs(features, history, season)
    predictions = {
        h: predict_all(engine, configs, h, [(season, g + h - 1) for g in weeks])
        for h in REPLAY_HORIZONS
    }
    names = [CURRENT, *configs]
    expected = {
        name: expected_points(
            inputs[0],
            {h: predictions[h][name].query("season_id == @season") for h in REPLAY_HORIZONS},
            weeks)
        for name in names
    }
    expected[FORM] = expected_points(inputs[0], None, weeks)

    jobs = [(name, start) for name in expected for start in starts]
    played = Parallel(n_jobs=WORKERS)(
        delayed(replay)(*inputs, expected[name], range(start, last + 1)) for name, start in jobs)
    return pd.concat([
        frame.assign(season_id=season, name=name, start=start)
        for (name, start), frame in zip(jobs, played)
    ], ignore_index=True)


def load_average(engine) -> pd.DataFrame:
    """FPL's average score of all managers, per finished gameweek."""
    return pd.read_sql(
        "SELECT season_id, gameweek_id, average_entry_score AS average FROM archive.gameweeks "
        "WHERE finished = true AND average_entry_score > 0", engine)


def weekly_gain(replays: pd.DataFrame, average: pd.DataFrame, column: str = "points"):
    """Points minus the average manager's: rows are gameweeks, columns are models.

    A gameweek's points are the mean over the simulated managers already playing.
    """
    points = replays.groupby(["season_id", "gameweek_id", "name"])[column].mean().unstack("name")
    baseline = average.set_index(["season_id", "gameweek_id"])["average"].reindex(points.index)
    if baseline.isna().any():
        raise ValueError(f"No average score for {baseline.index[baseline.isna()].tolist()}")
    return points.sub(baseline, axis=0)


def season_table(replays, average, errors: dict[str, pd.DataFrame]) -> str:
    """Gain over the average manager, and the errors on the same gameweeks at horizon 1."""
    gain = weekly_gain(replays, average)
    weekly_lineup = weekly_gain(replays, average, "points_weekly_lineup")
    per_week = replays.groupby("name")[["points", "transfers", "hits"]].mean()
    rows = []
    for name in gain.mean().sort_values(ascending=False).index:
        versus = "" if name == CURRENT else interval(*bootstrap_ci(gain[name] - gain[CURRENT]), 1)
        rows.append([
            name, interval(*bootstrap_ci(gain[name]), 1), f"{(gain[name] > 0).mean():.0%}",
            f"{weekly_lineup[name].mean():+.1f}", versus,
            f"{per_week.loc[name, 'transfers']:.1f}", f"{per_week.loc[name, 'hits']:.2f}",
            *(f"{errors[name][m].mean():.3f}" for m in ("rmse", "mae", "spearman_active")),
        ])
    return markdown(["model", "points per gameweek vs average manager", "gameweeks above average",
                     "with line-up re-picked weekly", "vs current", "transfers", "hits",
                     "RMSE", "MAE", "Spearman"], rows)


# --- command -----------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Rank the models")
    parser.add_argument("--final", action="store_true",
                        help="add the holdout and the season replays; only for a frozen design")
    args = parser.parse_args()

    from db.engine import engine

    configs, proposed = load_models()
    history, positions = load_history(engine), load_positions(engine)
    completed = load_completed(engine)
    fold_sets = {"Selection": SELECTION}
    if args.final:
        fold_sets["Holdout"] = holdout_folds(completed)

    sections = []
    for label, folds in fold_sets.items():
        by_horizon = [
            score_models(build_panel(history, positions, h, folds),
                         predict_all(engine, configs, h, folds), h)
            for h in HORIZONS
        ]
        scores = {name: average_horizons([s[name] for s in by_horizon]) for name in by_horizon[0]}
        sections.append(f"## {label} ({len(folds)} gameweeks)\n\n{accuracy_table(scores)}")
        print(sections[-1], end="\n\n", flush=True)
    if not args.final:
        return

    features, average = refit.load_table(engine), load_average(engine)
    replays, errors = [], []
    for season in REPLAY_STARTS:
        last = int(average.loc[average["season_id"] == season, "gameweek_id"].max())
        replays.append(replay_season(engine, configs, season, last, features, history))
        folds = [(season, g) for g in range(REPLAY_STARTS[season][0], last + 1)]
        errors.append(score_models(build_panel(history, positions, 1, folds),
                                   predict_all(engine, configs, 1, folds), 1))
        sections.append(f"## Season 20{season}/{season + 1}, GW{folds[0][1]}-{last}\n\n"
                        f"{season_table(replays[-1], average, errors[-1])}")
        print(sections[-1], end="\n\n", flush=True)

    together = {name: pd.concat([e[name] for e in errors]) for name in errors[0]}
    sections.append("## Both seasons together\n\n"
                    f"{season_table(pd.concat(replays), average, together)}")
    print(sections[-1], end="\n\n", flush=True)

    REPLAY_DIR.mkdir(exist_ok=True)
    pd.concat(replays).to_csv(REPLAY_DIR / "season_replays.csv", index=False)
    OUTPUT_PATH.write_text(
        "# Model leaderboard\n\nWritten by `python -m evaluation.leaderboard --final`. "
        f"How to read it: [RESULTS.md](RESULTS.md). Proposed model: `{proposed}`.\n\n"
        + "\n\n".join(sections) + "\n")
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
