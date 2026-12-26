from collections import Counter
from pathlib import Path

import pulp
import pytest
import yaml

import optimizer
from optimizer import select_squad

CONSTRAINTS = yaml.safe_load((Path(optimizer.__file__).parent / "config.yaml").read_text())["constraints"]
WEIGHTS = [1.0, 0.8, 0.6]
POOL_SIZE = {"GKP": 3, "DEF": 8, "MID": 8, "FWD": 6}
SQUAD_SIZE = {"GKP": 2, "DEF": 5, "MID": 5, "FWD": 3}
FORMATIONS = [(3, 4, 3), (3, 5, 2), (4, 3, 3), (4, 4, 2), (4, 5, 1), (5, 2, 3), (5, 3, 2), (5, 4, 1)]


def make_pool(points=1.0, price=4.0):
    """25 players over 13 clubs; opta codes are GKP 100+, DEF 200+, MID 300+, FWD 400+."""
    pool = []
    for base, (position, count) in enumerate(POOL_SIZE.items(), start=1):
        for n in range(count):
            code = base * 100 + n
            pool.append({
                "opta_code": code, "h1": points, "h2": points, "h3": points,
                "predicted_gameweek_id": 10, "season_id": 25,
                "web_name": f"P{code}", "first_name": "F", "second_name": f"P{code}",
                "team": f"Club{len(pool) % 13}", "position": position, "price": price,
            })
    return pool


def set_points(pool, codes, value):
    for p in pool:
        if p["opta_code"] in codes:
            p["h1"] = p["h2"] = p["h3"] = value


def first_squad_codes(pool):
    """A legal 15: the first players of each position."""
    return {p["opta_code"] for p in pool if p["opta_code"] % 100 < SQUAD_SIZE[p["position"]]}


def solve(pool, budget=100, chip=None, locked=(), existing=(), free_transfers=1, transfer_cost=2, **options):
    constraints = {**CONSTRAINTS, "transfer_cost": transfer_cost}
    return select_squad(pool, WEIGHTS, budget, chip, list(locked), set(existing), free_transfers, constraints, **options)


def codes_of(package, key="squad"):
    return {p["opta_code"] for p in package[key]}


def starting(squad):
    return Counter(p["position"] for p in squad if p["is_starter"])


def assert_legal(squad):
    assert len(squad) == 15
    assert Counter(p["position"] for p in squad) == SQUAD_SIZE
    assert max(Counter(p["club"] for p in squad).values()) <= 3
    xi = starting(squad)
    assert sum(xi.values()) == 11
    assert xi["GKP"] == 1
    assert xi["DEF"] >= 3
    assert xi["MID"] >= 2
    assert xi["FWD"] >= 1
    captains = [p for p in squad if p["is_captain"]]
    assert len(captains) == 1
    assert captains[0]["is_starter"]


@pytest.mark.parametrize("formation", FORMATIONS, ids=lambda f: "-".join(map(str, f)))
def test_every_legal_formation_is_reachable(formation):
    pool = make_pool()
    defenders, mids, forwards = formation
    best = {100} | {200 + n for n in range(defenders)} | {300 + n for n in range(mids)} | {400 + n for n in range(forwards)}
    set_points(pool, best, 10.0)

    squad_json, *_, status, _ = solve(pool)

    assert status == "optimal"
    assert_legal(squad_json["squad"])
    assert {p["opta_code"] for p in squad_json["squad"] if p["is_starter"]} == best


def test_only_one_goalkeeper_starts():
    pool = make_pool(points=5.0)
    set_points(pool, {100, 101}, 20.0)

    squad_json, *_, status, _ = solve(pool)

    assert status == "optimal"
    assert_legal(squad_json["squad"])
    assert starting(squad_json["squad"])["GKP"] == 1


def test_budget_and_club_limit_are_respected():
    pool = make_pool(points=2.0)
    stars = {200, 201, 300, 301, 400, 401}
    set_points(pool, stars, 20.0)
    for p in pool:
        if p["opta_code"] in stars:
            p["team"] = "Stars"
            p["price"] = 12.0

    squad_json, *_, status, _ = solve(pool, budget=75)

    assert status == "optimal"
    squad = squad_json["squad"]
    assert_legal(squad)
    assert sum(p["price"] for p in squad) <= 75 + 1e-6
    assert sum(p["club"] == "Stars" for p in squad) == 1  # 14 x 4.0 + 12.0 = 68; two stars would be 76


# A gain of g points a gameweek is worth 2.4 x g over the three weighted gameweeks. A free
# transfer must bring more than the transfer cost (2), a paid one more than 2 + 4.
@pytest.mark.parametrize("chip", [None, "bench_boost", "triple_captain"])
@pytest.mark.parametrize("gain, transfer_cost, expected", [
    (0.5, 2, 0),  # 1.2: not even worth the free transfer
    (1.0, 2, 1),  # 2.4: worth the free one, not a hit
    (2.0, 2, 1),  # 4.8: a hit alone would pay, a hit and the transfer cost do not
    (0.5, 0, 1),  # without the cost any gain uses the free one
])
def test_small_gains_do_not_spend_transfers(chip, gain, transfer_cost, expected):
    pool = make_pool(points=5.0 + gain)
    existing = first_squad_codes(pool)
    set_points(pool, existing, 5.0)

    _, transfers_in, transfers_out, hits, status, _ = solve(
        pool, chip=chip, existing=existing, transfer_cost=transfer_cost)

    assert status == "optimal"
    assert len(transfers_in["transfers"]) == expected
    assert len(transfers_out["transfers"]) == expected
    assert hits == 0


@pytest.mark.parametrize("chip", [None, "bench_boost"])
def test_a_worthwhile_hit_is_taken_and_counted(chip):
    pool = make_pool(points=5.0)
    existing = first_squad_codes(pool)
    set_points(pool, {205, 305}, 15.0)

    _, transfers_in, _, hits, status, _ = solve(pool, chip=chip, existing=existing)

    assert status == "optimal"
    assert codes_of(transfers_in, "transfers") == {205, 305}
    assert hits == 1


@pytest.mark.parametrize("chip", ["wildcard", "free_hit"])
def test_wildcard_and_free_hit_transfers_are_free(chip):
    pool = make_pool(points=5.5)
    existing = first_squad_codes(pool)
    set_points(pool, existing, 5.0)

    _, transfers_in, _, hits, status, _ = solve(pool, chip=chip, existing=existing)

    assert status == "optimal"
    assert len(transfers_in["transfers"]) > 1
    assert hits == 0


def test_locked_players_stay():
    pool = make_pool(points=5.0)
    locked = [101, 207, 307, 405]
    set_points(pool, set(locked), 0.0)

    squad_json, *_, status, _ = solve(pool, locked=locked, existing=locked)

    assert status == "optimal"
    assert_legal(squad_json["squad"])
    assert set(locked) <= codes_of(squad_json)


def test_excluded_players_are_not_picked():
    pool = make_pool(points=2.0)
    best = {100, 300, 400}
    set_points(pool, best, 20.0)

    everyone, *_ = solve(pool)
    squad_json, *_, status, _ = solve(pool, excluded_opta_codes=[100, 300, 999])

    assert best <= codes_of(everyone)
    assert status == "optimal"
    assert_legal(squad_json["squad"])
    assert codes_of(squad_json) & {100, 300, 400} == {400}


def test_excluding_an_owned_player_sells_him():
    pool = make_pool(points=5.0)
    existing = first_squad_codes(pool)

    _, transfers_in, transfers_out, hits, status, _ = solve(pool, existing=existing, excluded_opta_codes=[200])

    assert status == "optimal"
    assert codes_of(transfers_out, "transfers") == {200}
    assert len(transfers_in["transfers"]) == 1
    assert hits == 0


def test_excluding_too_many_is_infeasible_with_a_message():
    pool = make_pool()  # three goalkeepers, two needed

    squad_json, _, _, _, status, message = solve(pool, excluded_opta_codes=[100, 101])

    assert squad_json is None
    assert status == "infeasible"
    assert message == "No legal squad fits a budget of 100.0 with 0 locked players. Players left out: 2."


def test_infeasible_budget_has_a_message():
    pool = make_pool()
    locked = first_squad_codes(pool)

    squad_json, _, _, _, status, message = solve(pool, budget=41.3, locked=locked, existing=locked)

    assert squad_json is None
    assert status == "infeasible"
    assert message == "No legal squad fits a budget of 41.3 with 15 locked players."


def test_captain_is_the_best_next_gameweek_starter():
    pool = make_pool(points=2.0)
    for p in pool:
        if p["opta_code"] == 300:
            p.update(h1=12.0, h2=2.0, h3=2.0)
        if p["opta_code"] == 301:
            p.update(h1=9.0, h2=15.0, h3=15.0)

    squad_json, *_, status, _ = solve(pool)

    assert status == "optimal"
    assert [p["opta_code"] for p in squad_json["squad"] if p["is_captain"]] == [300]


@pytest.mark.parametrize("solver_status", [pulp.LpStatusNotSolved, pulp.LpStatusUndefined])
def test_solver_without_a_solution_is_an_error(monkeypatch, solver_status):
    def fake_solve(self, *args, **kwargs):
        self.status = solver_status
        return self.status

    monkeypatch.setattr(pulp.LpProblem, "solve", fake_solve)

    squad_json, _, _, _, status, message = solve(make_pool())

    assert squad_json is None
    assert status == "error"
    assert message
