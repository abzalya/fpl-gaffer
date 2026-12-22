# FPL Gaffer — Prediction Entry Point
# Version: 1.1.0
#
# Loads the production model for each horizon, predicts every player of the current
# season from the last finished gameweek's features, and writes all horizons to
# ml.predictions in one transaction, or nothing.
#
# Usage:
#   python predict.py                   # predict for all trained horizons
#   python predict.py --horizon 1       # predict h1 only
#   python predict.py --dry-run         # print the summary, write nothing

import argparse
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))

from db.engine import engine
from data.loader import (
    load_availability,
    load_deadline,
    load_last_gameweek,
    load_latest_features,
    load_player_names,
)
from registry.logger import resolve_artefact, save_predictions
from serving.model import ServingError, predict_points
from serving.rules import GONE_STATUSES


def _production_horizons() -> list[int]:
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT DISTINCT horizon FROM ml.model_artefacts
            WHERE is_production = TRUE ORDER BY horizon
        """)).fetchall()
    if not rows:
        raise ServingError("No production models found. Run main.py to train, then promote.py.")
    return [r[0] for r in rows]


def _load_production_artefact(horizon: int) -> dict:
    query = text("""
        SELECT run_id, algorithm, artefact_path, feature_cols, config_snapshot
        FROM ml.model_artefacts
        WHERE horizon = :horizon AND is_production = TRUE
        ORDER BY promoted_at DESC
        LIMIT 1
    """)
    with engine.connect() as conn:
        row = conn.execute(query, {"horizon": horizon}).mappings().fetchone()

    if row is None:
        raise ServingError(
            f"No production model found for horizon h{horizon}. "
            "Run main.py to train a model, then promote.py to put it in production."
        )
    return dict(row)


def predict_horizon(horizon: int, features: pd.DataFrame, availability: pd.DataFrame,
                    season_id: int, gameweek: int) -> tuple[str, pd.DataFrame]:
    """Model file name and the ml.predictions rows of one horizon."""
    artefact = _load_production_artefact(horizon)
    path = resolve_artefact(artefact["artefact_path"])
    points = predict_points(
        joblib.load(path),
        artefact["algorithm"],
        artefact["feature_cols"],
        artefact["config_snapshot"],
        features,
        horizon,
        availability,
    )
    rows = pd.DataFrame({
        "opta_code": features["opta_code"].astype(int),
        "predicted_points": points.round(4),
    }).assign(
        run_id=uuid.UUID(str(artefact["run_id"])),
        predicted_at=datetime.now(timezone.utc),
        season_id=season_id,
        features_gameweek_id=gameweek,
        predicted_gameweek_id=gameweek + horizon,
        horizon=horizon,
    )
    return path.name, rows


def _print_summary(horizon: int, model_file: str, rows: pd.DataFrame, features: pd.DataFrame,
                   availability: pd.DataFrame, names: pd.Series):
    blanks = int((features[f"fixture_count_h{horizon}"] == 0).sum())
    gone = int(features["opta_code"].map(availability["status"]).isin(GONE_STATUSES).sum())
    print(f"Horizon h{horizon} (GW{rows['predicted_gameweek_id'].iloc[0]}): {model_file}")
    print(f"  players: {len(rows)}, zero for a blank: {blanks}, zero for status u/n: {gone}")
    for row in rows.nlargest(10, "predicted_points").itertuples():
        print(f"    {names.get(row.opta_code, row.opta_code)!s:<20} {row.predicted_points:6.2f}")


def run(horizon: int | None, dry_run: bool):
    horizons = [horizon] if horizon is not None else _production_horizons()
    features, season_id, gameweek = load_latest_features()

    last_gameweek = load_last_gameweek(season_id)
    remaining = []
    for h in horizons:
        if gameweek + h > last_gameweek:
            print(f"Horizon h{h}: skipped (GW{gameweek + h} exceeds season max GW{last_gameweek}).")
        else:
            remaining.append(h)
    if not remaining:
        print("Nothing to predict: the season has no gameweek left for any horizon.")
        return

    availability = load_availability(season_id)
    names = load_player_names(season_id)
    results = {
        h: predict_horizon(h, features, availability, season_id, gameweek) for h in remaining
    }
    for h, (model_file, rows) in results.items():
        _print_summary(h, model_file, rows, features, availability, names)

    deadline = load_deadline(season_id, gameweek + 1)
    if deadline is not None and deadline < datetime.now(timezone.utc):
        print(f"Warning: the GW{gameweek + 1} deadline ({deadline:%Y-%m-%d %H:%M %Z}) has passed.",
              file=sys.stderr)

    if dry_run:
        print("Dry run: nothing written.")
        return

    all_rows = pd.concat([rows for _, rows in results.values()], ignore_index=True)
    with engine.begin() as conn:
        n = save_predictions(conn, all_rows)
    print(f"{n} predictions written to ml.predictions.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FPL Gaffer — Generate predictions")
    parser.add_argument(
        "--horizon",
        type=int,
        default=None,
        help="Horizon to predict (1, 2, or 3). Defaults to all registered horizons.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Compute and print, write nothing.")
    args = parser.parse_args(argv)

    try:
        run(args.horizon, args.dry_run)
    except (ServingError, FileNotFoundError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
