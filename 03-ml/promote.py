# FPL Gaffer — Promotion Entry Point
# Version: 1.0.0
"""The only way a trained model becomes the production model.

Usage:
  python promote.py --run-id ID                 # judge every horizon of that run
  python promote.py --run-id ID --dry-run       # judge and print, change nothing
  python promote.py --run-id ID --horizon 2     # that horizon only
  python promote.py --rollback --run-id ID [--horizon 2]

ID is a run_id of ml.model_artefacts, or a unique prefix of at least 8 characters.
The rules are in evaluation/gate.py. The horizons that pass are promoted, and the
decision is stored in ml.model_artefacts.gate of every judged model. A rollback makes
a former production model production again, without judging it.

Holdout: a new recipe is scored on the holdout folds only here, after its design is
frozen (--dry-run scores them too). A refused recipe must not be adjusted and
resubmitted on the same holdout gameweeks.

Exit codes: 0 every judged horizon promoted, 3 at least one refused, 1 error.
"""

import argparse
import sys
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).parent))

from data.loader import load_latest_features
from db.engine import engine
from evaluation import gate, refit
from evaluation.compare import MIN_COMMON_FOLDS
from evaluation.folds import SELECTION, holdout_folds
from evaluation.metrics import score_predictions
from evaluation.panel import build_panel, load_completed, load_history, load_positions
from evaluation.run import attach
from registry.logger import promote, record_gate, resolve_artefact
from serving.model import ServingError, predict_per_match, predict_points
from serving.rules import fixture_multiplier

MIN_PREFIX = 8


class PromoteError(RuntimeError):
    """A request that cannot be carried out."""


def load_registry() -> list[dict]:
    query = text("""
        SELECT id, run_id, run_at, horizon, algorithm, artefact_path, feature_cols,
               config_snapshot, is_production, promoted_at, gate
        FROM ml.model_artefacts
        ORDER BY id
    """)
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(query).mappings()]


def load_deadlines() -> dict:
    """{(season_id, gameweek): deadline_time}."""
    query = text("SELECT season_id, gameweek_id, deadline_time FROM archive.gameweeks")
    with engine.connect() as conn:
        return {(int(s), int(g)): deadline for s, g, deadline in conn.execute(query)}


def find_run(registry: list[dict], run_id: str, horizon: int | None) -> list[dict]:
    """The registry rows of one run, ordered by horizon."""
    prefix = run_id.strip().lower()
    if len(prefix) < MIN_PREFIX:
        raise PromoteError(f"Run id '{run_id}' is too short: give at least {MIN_PREFIX} characters")
    matches = sorted({str(r["run_id"]) for r in registry if str(r["run_id"]).startswith(prefix)})
    if not matches:
        raise PromoteError(f"Unknown run id '{run_id}'")
    if len(matches) > 1:
        raise PromoteError(f"Run id '{run_id}' is ambiguous: {', '.join(matches)}")

    rows = [r for r in registry
            if str(r["run_id"]) == matches[0] and horizon in (None, r["horizon"])]
    if not rows:
        raise PromoteError(f"Run {matches[0][:8]} has no model for horizon h{horizon}")
    return sorted(rows, key=lambda r: r["horizon"])


def production_row(registry: list[dict], horizon: int) -> dict | None:
    return next((r for r in registry if r["horizon"] == horizon and r["is_production"]), None)


def _short(row: dict | None) -> str:
    return "none" if row is None else str(row["run_id"])[:8]


def _recipe(row: dict) -> dict:
    return {
        "name": _short(row),
        "algorithm": row["algorithm"],
        "feature_cols": row["feature_cols"],
        "config_snapshot": row["config_snapshot"],
    }


@lru_cache(maxsize=None)
def _history():
    return load_history(engine), load_positions(engine)


def score(predictions: pd.DataFrame, horizon: int, folds) -> pd.DataFrame:
    """Per-fold metrics of per-match predictions, with the fixture rule."""
    history, positions = _history()
    panel = build_panel(history, positions, horizon, folds)
    scored = attach(panel, predictions, "predicted", horizon)
    scored["predicted"] *= fixture_multiplier(scored["fixture_count"])
    return score_predictions(scored, "predicted")


def score_refitted(row: dict, horizon: int, folds) -> pd.DataFrame:
    """The row's recipe, refitted for each fold."""
    return score(refit.predict(engine, _recipe(row), horizon, folds), horizon, folds)


def score_stored(row: dict, horizon: int, folds) -> pd.DataFrame:
    """The row's stored model, applied to the feature rows of gameweek target - horizon."""
    model = joblib.load(resolve_artefact(row["artefact_path"]))
    features = refit.load_table(engine)
    frames = []
    for season, target in folds:
        rows = refit.test_rows(features, season, target - horizon)
        predicted = predict_per_match(
            model, row["algorithm"], row["feature_cols"], row["config_snapshot"], rows
        )
        frames.append(pd.DataFrame({
            "season_id": season,
            "target_gw": target,
            "horizon": horizon,
            "opta_code": rows["opta_code"].to_numpy(),
            "predicted_points": predicted.to_numpy(),
        }))
    return score(pd.concat(frames, ignore_index=True), horizon, folds)


def check_artefact(row: dict, features: pd.DataFrame) -> str | None:
    """Why the stored model cannot serve the current players, or None.

    A missing file is an error, not a refusal.
    """
    path = resolve_artefact(row["artefact_path"])
    try:
        points = predict_points(
            joblib.load(path), row["algorithm"], row["feature_cols"], row["config_snapshot"],
            features, row["horizon"],
        )
    except Exception as error:  # any failure to load or predict refuses the model
        reason = (str(error).splitlines() or [""])[0]
        return f"cannot load and predict: {type(error).__name__}: {reason}"
    bad = int((~np.isfinite(points.to_numpy())).sum())
    if bad or len(points) != len(features):
        return f"{bad} predictions are not finite"
    return None


def gate_kind(candidate: dict, incumbent: dict | None) -> str:
    if incumbent is None:
        return "first"
    horizon = candidate["horizon"]
    hashes = {refit.recipe_hash(_recipe(row), horizon) for row in (candidate, incumbent)}
    return "refresh" if len(hashes) == 1 else "new_recipe"


def judge(candidate: dict, incumbent: dict | None, features: pd.DataFrame) -> gate.GateResult:
    horizon = candidate["horizon"]
    kind = gate_kind(candidate, incumbent)

    error = check_artefact(candidate, features)
    file_rule = gate.artefact_rule(len(features), error)
    if error:  # refused whatever the scores are: do not spend holdout folds on it
        return gate.GateResult(kind, horizon, [file_rule])

    if kind == "first":
        result = gate.first(score_refitted(candidate, horizon, SELECTION), horizon)
    elif kind == "new_recipe":
        holdout = holdout_folds(load_completed(engine))
        result = gate.new_recipe(
            score_refitted(candidate, horizon, SELECTION),
            score_refitted(incumbent, horizon, SELECTION),
            score_refitted(candidate, horizon, holdout),
            score_refitted(incumbent, horizon, holdout),
            horizon,
        )
    else:
        deadlines = load_deadlines()
        unseen = [
            fold for fold in holdout_folds(load_completed(engine))
            if deadlines.get(fold) is not None and deadlines[fold] > incumbent["run_at"]
        ]
        if len(unseen) < MIN_COMMON_FOLDS:
            result = gate.too_few_folds(len(unseen), horizon)
        else:
            result = gate.refresh(
                score_refitted(candidate, horizon, unseen),
                score_stored(incumbent, horizon, unseen),
                horizon,
            )
    result.rules.append(file_rule)
    return result


def judge_run(rows: list[dict], registry: list[dict], dry_run: bool) -> int:
    judged, refused = [], False
    features = None
    for row in rows:
        horizon = row["horizon"]
        if row["is_production"]:
            print(f"h{horizon}: refused, {_short(row)} is already production")
            refused = True
            continue
        if features is None:
            features, _, _ = load_latest_features()  # stale features fail before any scoring

        incumbent = production_row(registry, horizon)
        result = judge(row, incumbent, features)
        print(f"h{horizon}: {result.kind}, candidate {_short(row)}, production {_short(incumbent)}")
        print("\n".join(result.lines), flush=True)

        summary = result.summary()
        summary["incumbent_run_id"] = None if incumbent is None else str(incumbent["run_id"])
        judged.append((row, result.passed, summary))
        refused |= not result.passed

    if not dry_run and judged:
        with engine.begin() as conn:
            for row, passed, summary in judged:
                if passed:
                    promote(conn, row["id"], row["horizon"], summary)
                else:
                    record_gate(conn, row["id"], summary)

    for row, passed, _ in judged:
        if dry_run:
            outcome = "would be promoted" if passed else "would be refused"
        else:
            outcome = "promoted" if passed else "refused, production unchanged"
        print(f"h{row['horizon']}: {outcome}")
    if dry_run:
        print("Dry run: nothing changed.")
    return 3 if refused else 0


def rollback(rows: list[dict], registry: list[dict], dry_run: bool) -> int:
    allowed, refused = [], False
    for row in rows:
        horizon = row["horizon"]
        if row["is_production"]:
            print(f"h{horizon}: refused, {_short(row)} is already production")
            refused = True
        elif row["promoted_at"] is None:
            print(f"h{horizon}: refused, {_short(row)} was never production")
            refused = True
        else:
            resolve_artefact(row["artefact_path"])  # a missing file cannot be served
            current = production_row(registry, horizon)
            previous = row["gate"]
            if previous and previous.get("kind") == "rollback":
                previous = previous.get("previous")  # keep the last judgement, do not nest
            allowed.append((row, current, {
                "kind": "rollback",
                "date": datetime.now(timezone.utc).date().isoformat(),
                "replaced_run_id": None if current is None else str(current["run_id"]),
                "previous": previous,
            }))

    if not dry_run and allowed:
        with engine.begin() as conn:
            for row, _, record in allowed:
                promote(conn, row["id"], row["horizon"], record)

    for row, current, _ in allowed:
        verb = "would be rolled back" if dry_run else "rolled back"
        print(f"h{row['horizon']}: {verb} to {_short(row)} (was {_short(current)})")
    if dry_run:
        print("Dry run: nothing changed.")
    return 3 if refused else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FPL Gaffer — Promote a trained model")
    parser.add_argument("--run-id", required=True, help="Run id, or a unique prefix of 8+ characters.")
    parser.add_argument("--horizon", type=int, choices=[1, 2, 3], help="That horizon only.")
    parser.add_argument("--dry-run", action="store_true", help="Judge and print, change nothing.")
    parser.add_argument("--rollback", action="store_true",
                        help="Make a former production model production again, without judging.")
    args = parser.parse_args(argv)

    try:
        registry = load_registry()
        rows = find_run(registry, args.run_id, args.horizon)
        action = rollback if args.rollback else judge_run
        return action(rows, registry, args.dry_run)
    except (PromoteError, ServingError, FileNotFoundError, ValueError, SQLAlchemyError) as error:
        print(f"Error: {str(error).splitlines()[0]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
