# FPL Gaffer — ML Training Entry Point
# Version: 2.1.0
#
# Usage:
#   python main.py                                # train all horizons of config.yaml
#   python main.py --config config_lean_blend.yaml
#   python main.py --horizon 2                    # train h2 only
#   python main.py --triggered-by experiment      # mark run as an experiment
#   python main.py --triggered-by pipeline        # used by Airflow
#
# For each horizon the script:
#   1. Refits the recipe on the selection folds (evaluation/refit.py, cached)
#   2. Scores those predictions, with the fixture rule, against the actual points
#   3. Fits the final model on every usable row and saves it to artefacts/
#   4. Logs the run to ml.training_runs and ml.model_artefacts
#
# Training never changes what is served: every model is registered with
# is_production = FALSE. Only promote.py makes a model the production model.

import argparse
import sys
import uuid
import yaml
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

# Make imports work when running from the 03-ml directory
sys.path.insert(0, str(Path(__file__).parent))

from db.engine import engine
from evaluation import refit
from evaluation.folds import SELECTION
from evaluation.panel import build_panel, load_history, load_positions
from evaluation.run import attach
from registry.logger import save_run
from serving.model import algorithm_module
from serving.rules import fixture_multiplier
from training.recipe import fit_model, training_rows

VALID_TRIGGERED_BY = {"manual", "pipeline", "experiment"}
CONFIG_PATH = Path(__file__).parent / "config.yaml"
ARTEFACTS_DIR = Path(__file__).parent / "artefacts"


def load_config(path: Path) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def fold_metrics(features, panel, predictions, horizon: int) -> list[dict]:
    """Metrics of each selection fold: ruled predictions against the actual points."""
    scored = attach(panel, predictions, "predicted", horizon)
    scored["predicted"] *= fixture_multiplier(scored["fixture_count"])

    metrics = []
    for i, ((season, target), fold) in enumerate(scored.groupby(["season_id", "target_gw"])):
        season, v = int(season), int(target) - horizon
        actual, predicted = fold["actual"], fold["predicted"]
        metrics.append({
            "fold_index": i,
            "validation_season_id": season,
            "validation_gameweek_id": v,
            "n_train_rows": len(training_rows(features, horizon, season, v)),
            "n_val_rows": len(fold),
            "mae": round(float(mean_absolute_error(actual, predicted)), 4),
            "rmse": round(float(np.sqrt(mean_squared_error(actual, predicted))), 4),
            "r2": round(float(r2_score(actual, predicted)), 4),
        })
    return metrics


def main():
    parser = argparse.ArgumentParser(description="FPL Gaffer — Train ML model")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH,
                        help="Recipe to train. Default: config.yaml.")
    parser.add_argument(
        "--horizon",
        type=int,
        default=None,
        help="Override the horizon to train (1, 2, or 3). "
             "Defaults to all horizons listed in the config.",
    )
    parser.add_argument(
        "--triggered-by",
        dest="triggered_by",
        default="manual",
        choices=list(VALID_TRIGGERED_BY),
        help="Who/what triggered this run. Default: manual.",
    )
    args = parser.parse_args()

    config = load_config(args.config)
    algorithm = config["model"]["algorithm"]
    get_importances = algorithm_module(algorithm).feature_importances

    # Determine which horizons to train
    horizons_to_train = (
        [args.horizon] if args.horizon is not None
        else config["training"]["horizons"]
    )

    run_id = uuid.uuid4()
    run_at = datetime.now(timezone.utc)

    features = refit.load_table(engine)
    history = load_history(engine)
    positions = load_positions(engine)

    for horizon in horizons_to_train:
        recipe = refit.config_recipe(args.config.stem, config, features.columns, horizon)
        feature_cols = recipe["feature_cols"]

        predictions = refit.predict(engine, recipe, horizon, SELECTION)
        panel = build_panel(history, positions, horizon, SELECTION)
        folds = fold_metrics(features, panel, predictions, horizon)
        avg_metrics = {
            f"avg_{m}": round(float(np.mean([f[m] for f in folds])), 4)
            for m in ("mae", "rmse", "r2")
        }

        rows = training_rows(features, horizon)
        final_model = fit_model(config, feature_cols, rows, horizon)

        artefact_path = save_run(
            run_id=run_id,
            run_at=run_at,
            triggered_by=args.triggered_by,
            algorithm=algorithm,
            horizon=horizon,
            config_snapshot=config,
            fold_metrics=folds,
            final_model=final_model,
            feature_cols=feature_cols,
            feature_importances=get_importances(final_model, feature_cols),
            avg_metrics=avg_metrics,
            artefacts_dir=ARTEFACTS_DIR,
        )
        print(f"h{horizon}: {algorithm}, {len(feature_cols)} features, {len(rows)} rows, "
              f"mean MAE {avg_metrics['avg_mae']:.4f}, {artefact_path.name}", flush=True)

    print(f"Not served yet. Next: python promote.py --run-id {run_id}")


if __name__ == "__main__":
    main()
