# Main pipeline orchestration: get a payload, check it, load it.
#
#   python main.py                              fetch, then load
#   python main.py --raw-dir DIR                fetch, save the payload, then load
#   python main.py --fetch-only --raw-dir DIR   fetch and save; the database is not touched
#   python main.py --from-raw DIR               load a saved payload; no network call
#
# Exit codes: 0 success; 1 failure (including any player that could not be fetched);
# 2 no current gameweek (also argparse usage errors).
#
# Payload = {"bootstrap": <bootstrap-static>, "players": {player_id: <element-summary>}}

# Version 1.1.0
import argparse
import asyncio
import json
import sys
from pathlib import Path

import httpx

from db.engine import engine
from pipeline.fetch import fetch_bootstrap_static, fetch_all_player_details
from pipeline.load import load_all, current_gameweek_id, season_id_from_bootstrap

BOOTSTRAP_FILE = "bootstrap.json"
PLAYERS_FILE = "players.json"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest FPL data into Postgres.")
    parser.add_argument("--raw-dir", type=Path, help="also save the fetched payload to this directory")
    parser.add_argument("--fetch-only", action="store_true", help="save the payload and stop (needs --raw-dir)")
    parser.add_argument("--from-raw", type=Path, help="load a saved payload instead of fetching")
    args = parser.parse_args(argv)
    if args.from_raw and (args.raw_dir or args.fetch_only):
        parser.error("--from-raw cannot be combined with --raw-dir or --fetch-only")
    if args.fetch_only and not args.raw_dir:
        parser.error("--fetch-only needs --raw-dir")
    return args


async def fetch_payload() -> dict:
    """Failed players stay in the payload as Exception objects; the caller checks for them."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        print("Fetching bootstrap data...")
        bootstrap = await fetch_bootstrap_static(client)

        player_ids = [p["id"] for p in bootstrap["elements"]]
        print(f"Fetching details for {len(player_ids)} players...")
        results = await fetch_all_player_details(client, player_ids)

    return {"bootstrap": bootstrap, "players": dict(zip(player_ids, results))}


def failed_players(payload: dict) -> list[int]:
    """Ids of bootstrap players that have no element-summary in the payload."""
    summaries = payload["players"]
    return [p["id"] for p in payload["bootstrap"]["elements"] if not isinstance(summaries.get(p["id"]), dict)]


def refuse_existing(raw_dir: Path) -> None:
    for name in (BOOTSTRAP_FILE, PLAYERS_FILE):
        if (raw_dir / name).exists():
            raise FileExistsError(f"refusing to overwrite {raw_dir / name}")


def save_payload(payload: dict, raw_dir: Path) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    refuse_existing(raw_dir)
    for name, key in ((BOOTSTRAP_FILE, "bootstrap"), (PLAYERS_FILE, "players")):
        with open(raw_dir / name, "x", encoding="utf-8") as f:
            json.dump(payload[key], f)


def read_payload(raw_dir: Path) -> dict:
    with open(raw_dir / BOOTSTRAP_FILE, encoding="utf-8") as f:
        bootstrap = json.load(f)
    with open(raw_dir / PLAYERS_FILE, encoding="utf-8") as f:
        players = json.load(f)
    # JSON object keys are strings; player ids are ints
    return {"bootstrap": bootstrap, "players": {int(k): v for k, v in players.items()}}


def main(argv=None) -> int:
    args = parse_args(argv)

    if args.from_raw:
        payload = read_payload(args.from_raw)
    else:
        if args.raw_dir:
            refuse_existing(args.raw_dir)   # fail before the fetch, not after it
        payload = asyncio.run(fetch_payload())

    failed = failed_players(payload)
    if failed:
        print(f"Failed to get details for {len(failed)} player(s): {', '.join(map(str, failed))}. "
              "Nothing was written.", file=sys.stderr)
        return 1

    if args.raw_dir:
        save_payload(payload, args.raw_dir)
        print(f"Payload saved to {args.raw_dir}.")

    if current_gameweek_id(payload["bootstrap"]) is None:
        print("No current gameweek in bootstrap data. Nothing was loaded.", file=sys.stderr)
        return 2

    if args.fetch_only:
        print(f"Fetch completed: {len(payload['players'])} players.")
        return 0

    season_id = season_id_from_bootstrap(payload["bootstrap"])
    with engine.begin() as conn:
        counts = load_all(conn, payload)

    print(f"Pipeline completed successfully for season {season_id}. Rows written:")
    for table, count in counts.items():
        print(f"  {table}: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
