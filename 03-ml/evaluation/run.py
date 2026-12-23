"""Score predictions on the pinned folds against baselines and the production model.

Run from 03-ml:
  python -m evaluation.run [--recipe name=config.yaml ...] [--predictions name=path.csv ...]
                           [--horizon H] [--holdout] [--write-baselines]

A recipe is refitted per fold like production and scored raw and with the fixture rule.

A candidate CSV has columns season_id, target_gw, horizon, opta_code, predicted_points.
"""

import argparse
from pathlib import Path

import pandas as pd
import yaml

from evaluation import refit
from evaluation.compare import FOLD_KEYS, MIN_COMMON_FOLDS, paired
from evaluation.folds import SELECTION, holdout_folds
from evaluation.metrics import POSITIONS, score_predictions
from evaluation.panel import build_panel, load_completed, load_history, load_positions
from serving.rules import fixture_multiplier

HORIZONS = [1, 2, 3]
NAIVE = ["pts_rolling_3", "minutes_rolling_3", "ict_index_rolling_3", "price"]
REFERENCE = "production+rule"
MAIN_METRICS = ["spearman_active", "spearman_all", "top11", "top20", "mae", "rmse"]
METRICS = (
    ["spearman_active"]
    + [f"spearman_active_{name}" for name in POSITIONS.values()]
    + ["spearman_all", "top11", "top20", "mae", "rmse", "n", "n_active"]
)
MAX_MISSING = 0.01
BASELINES_PATH = Path(__file__).parent / "baselines" / "selection.csv"


def attach(panel: pd.DataFrame, predictions: pd.DataFrame, name: str, horizon: int):
    """Left join predictions to the panel as column `name`."""
    rows = predictions[predictions["horizon"] == horizon]
    rows = rows[FOLD_KEYS + ["opta_code", "predicted_points"]]
    merged = panel.merge(
        rows.rename(columns={"predicted_points": name}),
        on=FOLD_KEYS + ["opta_code"], how="left", validate="one_to_one",
    )
    missing = merged[name].isna().groupby([merged["season_id"], merged["target_gw"]]).mean()
    if (missing > MAX_MISSING).any():
        season, target = missing.idxmax()
        raise ValueError(
            f"{name} h{horizon}: {missing.max():.1%} of pool players have no prediction "
            f"(season {season} GW{target})"
        )
    merged[name] = merged[name].fillna(0.0)
    return merged


def score_horizon(panel: pd.DataFrame, predictions: dict, horizon: int, ruled_names=()) -> dict:
    """{name: per-fold metrics} for baselines and predictions.

    Baselines, production and ruled_names are also scored with the fixture rule.
    """
    ruled_names = {*NAIVE, "production", *ruled_names}
    for name, frame in predictions.items():
        panel = attach(panel, frame, name, horizon)
    multiplier = fixture_multiplier(panel["fixture_count"])
    scores = {}
    for name in NAIVE + list(predictions):
        scores[name] = score_predictions(panel, name)
        if name in ruled_names:
            ruled = panel.assign(**{f"{name}+rule": panel[name] * multiplier})
            scores[f"{name}+rule"] = score_predictions(ruled, f"{name}+rule")
    return scores


def markdown(header: list, rows: list) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def report(scores: dict, horizon: int, label: str) -> str:
    folds = len(scores[REFERENCE])
    summary = []
    for name, table in scores.items():
        cells = [name]
        for metric in METRICS:
            digits = 0 if metric in ("n", "n_active") else 3
            cells.append(f"{table[metric].mean():.{digits}f} ({table[metric].std():.{digits}f})")
        summary.append(cells)

    deltas = []
    for name, table in scores.items():
        if name == REFERENCE:
            continue
        if folds >= MIN_COMMON_FOLDS:
            result = paired(table, scores[REFERENCE], MAIN_METRICS)
            cells = [
                f"{r['mean']:+.3f} [{r['low']:+.3f}, {r['high']:+.3f}]" for r in result.values()
            ]
        else:  # too few folds for an interval: the sign is what gets checked
            cells = [
                f"{table[m].mean() - scores[REFERENCE][m].mean():+.3f}" for m in MAIN_METRICS
            ]
        deltas.append([name, *cells])

    interval = "95% bootstrap interval" if folds >= MIN_COMMON_FOLDS else "no interval"
    return "\n\n".join([
        f"### {label}, h{horizon} ({folds} folds)",
        "Mean (standard deviation) over folds.",
        markdown(["name", *METRICS], summary),
        f"Paired delta against {REFERENCE}, {interval}.",
        markdown(["name", *MAIN_METRICS], deltas),
    ])


def baseline_rows(scores: dict, horizon: int) -> list:
    return [
        table.assign(name=name, horizon=horizon)[["name", "horizon", *FOLD_KEYS, *METRICS]]
        for name, table in scores.items()
    ]


def _named_path(value: str):
    name, separator, path = value.partition("=")
    reserved = {"production", *NAIVE}
    if not separator or not name or not path or name in reserved or name.endswith("+rule"):
        raise argparse.ArgumentTypeError(f"expected name=path with a new name, got {value!r}")
    return name, path


def main():
    parser = argparse.ArgumentParser(description="Evaluate point predictions")
    parser.add_argument("--predictions", nargs="+", type=_named_path, default=[],
                        metavar="name=path.csv")
    parser.add_argument("--recipe", action="append", type=_named_path, default=[],
                        metavar="name=config.yaml", help="repeatable")
    parser.add_argument("--horizon", type=int, choices=HORIZONS)
    parser.add_argument("--holdout", action="store_true",
                        help="also score the holdout folds; only once a design is frozen")
    parser.add_argument("--write-baselines", action="store_true")
    args = parser.parse_args()
    if args.write_baselines and args.horizon:
        parser.error("--write-baselines needs all horizons; drop --horizon")
    if args.write_baselines and (args.recipe or args.predictions):
        parser.error("--write-baselines takes no --recipe or --predictions: "
                     "their rows would end up in the baselines file")
    names = [name for name, _ in args.recipe + args.predictions]
    if len(names) != len(set(names)):
        parser.error("--recipe and --predictions names must be different")

    from db.engine import engine

    history = load_history(engine)
    positions = load_positions(engine)
    fold_sets = {"Selection": SELECTION}
    if args.holdout:
        fold_sets["Holdout"] = holdout_folds(load_completed(engine))
    candidates = {name: pd.read_csv(path) for name, path in args.predictions}
    configs = {name: yaml.safe_load(Path(path).read_text()) for name, path in args.recipe}
    columns = list(refit.load_table(engine).columns) if configs else []

    rows = []
    for horizon in [args.horizon] if args.horizon else HORIZONS:
        for label, folds in fold_sets.items():
            panel = build_panel(history, positions, horizon, folds)
            recipes = [refit.production_recipe(engine, horizon)] + [
                refit.config_recipe(name, config, columns, horizon)
                for name, config in configs.items()
            ]
            predictions = {
                **{r["name"]: refit.predict(engine, r, horizon, folds) for r in recipes},
                **candidates,
            }
            scores = score_horizon(panel, predictions, horizon, ruled_names=configs)
            print(report(scores, horizon, label), end="\n\n", flush=True)
            if label == "Selection":
                rows += baseline_rows(scores, horizon)

    if args.write_baselines:
        BASELINES_PATH.parent.mkdir(parents=True, exist_ok=True)
        pd.concat(rows, ignore_index=True).to_csv(
            BASELINES_PATH, index=False, float_format="%.6f"
        )
        print(f"Wrote {BASELINES_PATH}")


if __name__ == "__main__":
    main()
