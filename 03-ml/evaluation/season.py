"""Replay a season: a simulated manager follows the app every gameweek and scores real points.

Before gameweek g the manager knows the predictions made after gameweek g - 1 and the
prices at the deadline of g. The app's solver picks squad, line-up and captain. Then the
FPL rules apply: one free transfer a week, up to five saved, 4 points for each extra one,
automatic substitutions, vice-captain, and half of a price rise kept when selling.

Not simulated: chips, and injury news (not stored for past gameweeks). Money is in tenths.
"""

import importlib.util
from itertools import product
from pathlib import Path

import pandas as pd
import yaml

OPTIMIZER_DIR = Path(__file__).resolve().parents[2] / "04-optimizer"
POSITIONS = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}
START_BUDGET = 1000
MAX_FREE_TRANSFERS = 5


def load_solver():
    """(select_squad, constraints). Loaded by path: stages share top-level package names."""
    spec = importlib.util.spec_from_file_location("fpl_optimizer", OPTIMIZER_DIR / "optimizer.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = yaml.safe_load((OPTIMIZER_DIR / "config.yaml").read_text())
    return module.select_squad, config["constraints"]


# --- FPL rules ---------------------------------------------------------------

def sell_price(bought: int, now: int) -> int:
    """Half of a rise is kept, rounded down to a tenth; a fall counts in full."""
    return bought + (now - bought) // 2 if now > bought else now


def next_free_transfers(free: int, made: int) -> int:
    return min(MAX_FREE_TRANSFERS, max(0, free - made) + 1)


def is_legal(eleven, position: dict) -> bool:
    count = {name: sum(position[c] == name for c in eleven) for name in POSITIONS.values()}
    return (len(eleven) == 11 and count["GKP"] == 1 and count["DEF"] >= 3
            and count["MID"] >= 2 and count["FWD"] >= 1)


def score_lineup(eleven, bench, captain, vice, position: dict, points: dict, minutes: dict) -> int:
    """Points of a line-up after automatic substitutions. bench is in order of preference."""
    def played(code):
        return minutes.get(code, 0) > 0

    final = list(eleven)
    for absent in [code for code in eleven if not played(code)]:
        for substitute in bench:
            if substitute in final or not played(substitute):
                continue
            changed = [substitute if code == absent else code for code in final]
            if is_legal(changed, position):
                final = changed
                break
    total = sum(points.get(code, 0) for code in final)
    armband = next((code for code in (captain, vice) if played(code)), None)
    return int(total + points.get(armband, 0))


def best_eleven(squad, expected: dict, position: dict) -> list:
    """The legal eleven with the most expected points next gameweek."""
    ranked = {
        name: sorted((c for c in squad if position[c] == name), key=lambda c: (-expected[c], c))
        for name in POSITIONS.values()
    }
    options = [
        ranked["GKP"][:1] + ranked["DEF"][:d] + ranked["MID"][:m] + ranked["FWD"][:f]
        for d, m, f in product(range(3, 6), range(2, 6), range(1, 4)) if d + m + f == 10
    ]
    return max(options, key=lambda eleven: sum(expected[c] for c in eleven))


# --- replay ------------------------------------------------------------------

def weekly_pool(features: pd.DataFrame, prices: pd.DataFrame, gameweek: int,
                predictions: dict[int, pd.Series]) -> pd.DataFrame:
    """Players the manager can hold before `gameweek`, indexed by opta_code.

    features and prices are one season's. A player without a row for the last gameweek
    stays in the pool with 0 expected points, so that an owned player can be sold.
    """
    known = features[features["gameweek_id"] < gameweek].sort_values("gameweek_id")
    pool = known.groupby("opta_code").tail(1).set_index("opta_code")[["element_type", "team_id"]]
    pool = pool.rename(columns={"team_id": "team"})
    pool["position"] = pool["element_type"].map(POSITIONS)
    quoted = prices[prices["gameweek_id"] <= gameweek].sort_values("gameweek_id")
    pool["price"] = quoted.groupby("opta_code")["price"].last().reindex(pool.index).astype(int)
    for horizon, points in predictions.items():
        pool[f"h{horizon}"] = points.reindex(pool.index).fillna(0.0).astype(float)
    return pool.sort_index()


def replay(features, prices, results, predictions, weeks, solver=None) -> pd.DataFrame:
    """One manager through `weeks` (consecutive); one row per gameweek.

    results is indexed by (gameweek_id, opta_code) with points and minutes.
    predictions maps gameweek -> {horizon: expected points by opta_code}, fixture rule applied.
    """
    select_squad, constraints = solver or load_solver()
    bought: dict[int, int] = {}  # opta_code -> price paid
    bank, free = START_BUDGET, 0
    rows = []

    for gameweek in weeks:
        pool = weekly_pool(features, prices, gameweek, predictions[gameweek])
        horizons = sorted(predictions[gameweek])
        weights = [constraints["horizon_weights"][h] for h in horizons]
        value = pool["price"].to_dict()  # what a player costs, or brings in if owned
        value.update({c: sell_price(paid, value[c]) for c, paid in bought.items()})
        players = [
            {"opta_code": code, "web_name": str(code), "team": row.team, "position": row.position,
             "price": value[code] / 10, "predicted_gameweek_id": gameweek,
             **{f"h{h}": getattr(row, f"h{h}") for h in horizons}}
            for code, row in zip(pool.index.tolist(), pool.itertuples())
        ]
        budget = bank + sum(value[c] for c in bought)
        squad, _, _, hits, status, error = select_squad(
            players, weights, budget / 10, None, [], list(bought), free, constraints
        )
        if status != "optimal":
            raise RuntimeError(f"Gameweek {gameweek}: {status}, {error}")

        picked = squad["squad"]
        codes = [p["opta_code"] for p in picked]
        incoming = [c for c in codes if c not in bought]
        bank = budget - sum(value[c] for c in codes)
        if bank < 0:
            raise RuntimeError(f"Gameweek {gameweek}: the squad costs {-bank} tenths too much")
        made = len(incoming) if bought else 0
        free = next_free_transfers(free, made) if bought else 1
        bought = {c: bought.get(c, value[c]) for c in codes}

        position, expected = pool["position"].to_dict(), pool["h1"].to_dict()
        actual = results.loc[gameweek]
        points, minutes = actual["points"].to_dict(), actual["minutes"].to_dict()

        def scored(eleven, captain):
            def best_first(group):
                return sorted(group, key=lambda c: (-expected[c], c))
            vice = best_first(c for c in eleven if c != captain)[0]
            bench = best_first(c for c in codes if c not in eleven)
            return score_lineup(eleven, bench, captain, vice, position, points, minutes)

        captain = next(p["opta_code"] for p in picked if p["is_captain"])
        eleven = [p["opta_code"] for p in picked if p["is_starter"]]
        weekly = best_eleven(codes, expected, position)
        rows.append({
            "gameweek_id": gameweek,
            "points": scored(eleven, captain) - 4 * hits,
            "points_weekly_lineup":
                scored(weekly, max(weekly, key=lambda c: (expected[c], -c))) - 4 * hits,
            "transfers": made,
            "hits": hits,
            "value": bank + sum(value[c] for c in codes),
        })
    return pd.DataFrame(rows)
