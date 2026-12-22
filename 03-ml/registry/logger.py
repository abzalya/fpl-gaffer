# Persists training run metadata, model artefact records, and predictions to the ml schema.
# Version: 1.3.0

import uuid
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from db.engine import engine
from db.schema import ml_training_runs, ml_model_artefacts, ml_predictions

ARTEFACTS_DIR = Path(__file__).resolve().parents[1] / "artefacts"


def resolve_artefact(stored_path: str) -> Path:
    """Path of a registered model file, wherever the repository lives.

    Only the file name of the stored path counts; older rows hold absolute paths.
    """
    name = stored_path.replace("\\", "/").rsplit("/", 1)[-1]
    path = ARTEFACTS_DIR / name
    if not path.is_file():
        raise FileNotFoundError(f"Model file {name} is missing from {ARTEFACTS_DIR}")
    return path


def save_run(
    *,
    run_id: uuid.UUID,
    run_at: datetime,
    triggered_by: str,
    algorithm: str,
    horizon: int,
    config_snapshot: dict,
    fold_metrics: list[dict],
    final_model,
    feature_cols: list[str],
    feature_importances: dict,
    avg_metrics: dict,
    artefacts_dir: Path,
):
    """Store a trained model. It is not served until promote() makes it production."""
    short_id = str(run_id)[:8]
    ts = run_at.strftime("%Y%m%d_%H%M%S")
    pkl_filename = f"{algorithm}_h{horizon}_{ts}_{short_id}.pkl"
    artefact_path = artefacts_dir / pkl_filename

    # 1. Save fold metrics to ml.training_runs
    fold_rows = [
        {
            "run_id": run_id,
            "run_at": run_at,
            "triggered_by": triggered_by,
            "algorithm": algorithm,
            "horizon": horizon,
            "config_snapshot": config_snapshot,
            "fold_index": f["fold_index"],
            "validation_season_id": f["validation_season_id"],
            "validation_gameweek_id": f["validation_gameweek_id"],
            "n_train_rows": f["n_train_rows"],
            "n_val_rows": f["n_val_rows"],
            "mae": f["mae"],
            "rmse": f["rmse"],
            "r2": f["r2"],
        }
        for f in fold_metrics
    ]

    with engine.begin() as conn:
        conn.execute(ml_training_runs.insert(), fold_rows)

    # 2. Save model to disk
    artefacts_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(final_model, artefact_path)

    # 3. Register the model, not in production
    with engine.begin() as conn:
        conn.execute(
            ml_model_artefacts.insert().values(
                run_id=run_id,
                run_at=run_at,
                triggered_by=triggered_by,
                algorithm=algorithm,
                horizon=horizon,
                artefact_path=pkl_filename,
                feature_cols=feature_cols,
                feature_importances=feature_importances,
                config_snapshot=config_snapshot,
                n_folds=len(fold_metrics),
                avg_mae=avg_metrics["avg_mae"],
                avg_rmse=avg_metrics["avg_rmse"],
                avg_r2=avg_metrics["avg_r2"],
                is_production=False,
                promoted_at=None,
            )
        )

    return artefact_path


def promote(conn, artefact_id: int, horizon: int, gate: dict):
    """Make one registered model the horizon's production model, in the caller's transaction."""
    conn.execute(
        ml_model_artefacts.update()
        .where(ml_model_artefacts.c.horizon == horizon)
        .where(ml_model_artefacts.c.is_production == True)
        .values(is_production=False)
    )
    result = conn.execute(
        ml_model_artefacts.update()
        .where(ml_model_artefacts.c.id == artefact_id)
        .where(ml_model_artefacts.c.horizon == horizon)
        .values(is_production=True, promoted_at=datetime.now(timezone.utc), gate=gate)
    )
    if result.rowcount != 1:  # raising rolls the demotion back
        raise ValueError(f"No model with id {artefact_id} for horizon h{horizon}")


def record_gate(conn, artefact_id: int, gate: dict):
    """Store the decision on a model that was not promoted."""
    conn.execute(
        ml_model_artefacts.update()
        .where(ml_model_artefacts.c.id == artefact_id)
        .values(gate=gate)
    )


def save_predictions(conn, rows: pd.DataFrame) -> int:
    """Upsert prediction rows on the caller's connection, so the caller owns the transaction."""
    stmt = pg_insert(ml_predictions).values(rows.to_dict("records"))
    stmt = stmt.on_conflict_do_update(
        constraint="uq_predictions_player_gw_horizon",
        set_={
            "run_id": stmt.excluded.run_id,
            "predicted_at": stmt.excluded.predicted_at,
            "features_gameweek_id": stmt.excluded.features_gameweek_id,
            "predicted_points": stmt.excluded.predicted_points,
        },
    )
    conn.execute(stmt)
    return len(rows)
