import pandas as pd
import pytest

from evaluation.season import (
    best_eleven,
    is_legal,
    load_solver,
    next_free_transfers,
    replay,
    score_lineup,
    sell_price,
)

# 1-2 keepers, 11-15 defenders, 21-25 midfielders, 31-33 forwards
POSITION = {
    **{c: "GKP" for c in (1, 2)}, **{c: "DEF" for c in range(11, 16)},
    **{c: "MID" for c in range(21, 26)}, **{c: "FWD" for c in range(31, 34)},
}
ELEVEN = [1, 11, 12, 13, 21, 22, 23, 24, 31, 32, 33]  # 3-4-3
BENCH = [25, 14, 15, 2]
ALL_PLAY = {c: 90 for c in POSITION}
ONE_EACH = {c: 1 for c in POSITION}


def score(points=ONE_EACH, absent=(), captain=31, vice=21, bench=BENCH):
    minutes = {**ALL_PLAY, **{c: 0 for c in absent}}
    points = {c: 0 if c in absent else p for c, p in points.items()}
    return score_lineup(ELEVEN, bench, captain, vice, POSITION, points, minutes)


@pytest.mark.parametrize("bought, now, expected", [
    (50, 50, 50), (50, 51, 50), (50, 52, 51), (50, 55, 52), (50, 47, 47),
])
def test_sell_price_keeps_half_of_a_rise(bought, now, expected):
    assert sell_price(bought, now) == expected


@pytest.mark.parametrize("free, made, expected", [(1, 0, 2), (1, 1, 1), (1, 3, 1), (5, 0, 5), (5, 2, 4)])
def test_free_transfers_are_saved_up_to_five(free, made, expected):
    assert next_free_transfers(free, made) == expected


def test_captain_counts_twice_and_the_bench_does_not_count():
    assert score() == 12
    assert score({**ONE_EACH, 31: 10, 25: 50}) == 10 + 10 + 10


def test_vice_captain_takes_over_only_if_the_captain_does_not_play():
    points = {**ONE_EACH, 31: 10, 21: 7}
    assert score(points) == 9 + 7 + 10 + 10
    assert score(points, absent=[31]) == 9 + 7 + 7 + 1  # 25 comes on for 31
    assert score(ONE_EACH, absent=[31, 21]) == 11       # nobody has the armband


def test_substitutes_come_on_in_order_and_keep_the_formation_legal():
    points = {**ONE_EACH, 25: 5, 14: 6, 15: 7, 2: 8}
    assert score(points, absent=[22]) == 10 + 5 + 1   # first on the bench
    assert score(points, absent=[13]) == 10 + 6 + 1   # three defenders are needed
    assert score(points, absent=[1]) == 10 + 8 + 1    # only a keeper replaces a keeper
    assert score(points, absent=[22, 25]) == 10 + 6 + 1  # skips one who did not play


def test_best_eleven_is_legal_and_takes_the_best_players():
    expected = {c: 1.0 for c in POSITION} | {14: 5.0, 15: 5.0, 11: 5.0, 12: 5.0, 13: 5.0}
    eleven = best_eleven(POSITION, expected, POSITION)
    assert is_legal(eleven, POSITION)
    assert {11, 12, 13, 14, 15} <= set(eleven)


# --- a small league through the real solver ----------------------------------

# 12 players per position; code % 12 is both the club and the strength
CODES = {position: range(120 * position, 120 * position + 12) for position in (1, 2, 3, 4)}


def league(weeks=5):
    players = [(c, position, c % 12) for position, codes in CODES.items() for c in codes]
    features = pd.DataFrame([
        {"opta_code": c, "gameweek_id": g, "element_type": e, "team_id": t}
        for g in range(1, weeks + 1) for c, e, t in players
    ])
    prices = features[["opta_code", "gameweek_id"]].assign(price=50)
    results = features[["opta_code", "gameweek_id"]].assign(points=2, minutes=90)
    expected = pd.Series({c: 1 + (c % 12) / 10 for c, _, _ in players})
    predictions = {g: {1: expected, 2: expected} for g in range(2, weeks + 1)}
    return features, prices, results.set_index(["gameweek_id", "opta_code"]), predictions


@pytest.fixture(scope="module")
def solver():
    """The app's solver without its charge per transfer, so that any gain uses a free one."""
    select_squad, constraints = load_solver()
    return select_squad, {**constraints, "transfer_cost": 0}


def test_an_unchanged_forecast_needs_no_transfers(solver):
    features, prices, results, predictions = league()
    played = replay(features, prices, results, predictions, range(2, 6), solver)
    assert played["points"].tolist() == [24] * 4  # 11 players and the captain again, 2 each
    assert played["transfers"].tolist() == [0] * 4
    assert played["value"].tolist() == [1000] * 4


def test_transfers_beyond_the_free_ones_cost_four_points(solver):
    features, prices, results, predictions = league()
    stars = predictions[3][1].copy()
    stars[[360, 480]] = 30.0  # the weakest midfielder and forward suddenly look brilliant
    predictions[3] = {1: stars, 2: stars}
    played = replay(features, prices, results, predictions, range(2, 4), solver)
    assert played["transfers"].tolist() == [0, 2]
    assert played["hits"].tolist() == [0, 1]
    assert played["points"].tolist() == [24, 20]


def test_the_price_paid_is_remembered_between_gameweeks(solver):
    features, prices, results, predictions = league()
    prices["price"] = prices["gameweek_id"].map({1: 50, 2: 50, 3: 52, 4: 53, 5: 53})
    played = replay(features, prices, results, predictions, range(2, 5), solver)
    # 250 in the bank; each of 15 players bought at 50 sells for 51 at both 52 and 53
    assert played["value"].tolist() == [1000, 1015, 1015]


def test_only_prices_and_players_known_at_the_deadline_are_used(solver):
    features, prices, results, predictions = league()
    before = replay(features, prices, results, predictions, range(2, 4), solver)
    later = prices["gameweek_id"] > 3
    features.loc[features["gameweek_id"] >= 3, "team_id"] = 99
    prices.loc[later, "price"] = 999
    after = replay(features, prices, results, predictions, range(2, 4), solver)
    pd.testing.assert_frame_equal(before, after)


def test_players_who_left_can_still_be_sold(solver):
    features, prices, results, predictions = league()
    gone = [489, 490, 491]  # the three best forwards
    left = features["opta_code"].isin(gone) & (features["gameweek_id"] >= 2)
    predictions[3] = {h: p.drop(gone) for h, p in predictions[3].items()}
    played = replay(features[~left], prices, results, predictions, range(2, 4), solver)
    assert played["transfers"].tolist() == [0, 1]  # the free one: a line-up needs a forward
