import pandas as pd
import pytest

from evaluation import production
from evaluation.panel import build_panel
from evaluation.run import attach

# Teams 1 to 4. fixture_id: (gameweek, home, away)
FIXTURES = {
    1: (1, 1, 2), 2: (1, 3, 4),
    3: (2, 1, 3), 4: (2, 1, 4), 5: (2, 2, 3),  # team 1 and team 3 play twice
    6: (3, 2, 1),                               # teams 3 and 4 blank
    7: (4, 1, 3), 8: (4, 4, 2),
    9: (5, 1, 2), 10: (5, 3, 4), 11: (5, 1, 4),
}
# player 10 stays at team 1; 30 moves from team 3 to team 1 in GW4; 40 joins in GW4.
SQUADS = {
    10: {1: 1, 2: 1, 3: 1, 4: 1, 5: 1},
    20: {1: 2, 2: 2, 3: 2, 4: 2, 5: 2},
    30: {1: 3, 2: 3, 4: 1, 5: 1},
    40: {4: 4, 5: 4},
    # ensures every fixture has rows from both sides
    1001: {g: 1 for g in range(1, 6)}, 1002: {g: 2 for g in range(1, 6)},
    1003: {g: 3 for g in range(1, 6)}, 1004: {g: 4 for g in range(1, 6)},
}


def history():
    rows = []
    for player, teams in SQUADS.items():
        for fixture, (gameweek, home, away) in FIXTURES.items():
            team = teams.get(gameweek)
            if team not in (home, away):
                continue
            rows.append({
                "opta_code": player, "season_id": 25, "gameweek_id": gameweek,
                "fixture_id": fixture, "was_home": team == home,
                "opponent_team_id": away if team == home else home,
                "total_points": fixture, "minutes": 90, "ict_index": float(fixture),
                "value": 50 + fixture,
            })
    return pd.DataFrame(rows)


def positions():
    return pd.DataFrame({"opta_code": list(SQUADS), "season_id": 25, "element_type": 3})


def panel(data, horizon, target):
    return build_panel(data, positions(), horizon, [(25, target)]).set_index("opta_code")


def test_double_gameweek_is_one_row():
    row = panel(history(), 1, 2).loc[10]
    assert row["actual"] == 3 + 4
    assert row["minutes_actual"] == 180
    assert row["fixture_count"] == 2


def test_blank_gameweek():
    result = panel(history(), 1, 3)
    assert result.loc[30, ["actual", "minutes_actual", "fixture_count"]].tolist() == [0, 0, 0]


def test_rolling_is_per_fixture_and_skips_blanks():
    # player 30, v = 3: GW1 (fixture 2) and GW2 (fixtures 3, 5); GW3 is blank, not zero
    row = panel(history(), 1, 4).loc[30]
    assert row["pts_rolling_3"] == pytest.approx((2 + 3 + 5) / 3)
    assert row["minutes_rolling_3"] == 90
    assert row["price"] == 55  # last fixture of GW2


def test_transfer_uses_team_at_v():
    assert panel(history(), 1, 5).loc[30, "fixture_count"] == 2  # team 1 in GW5
    assert panel(history(), 2, 5).loc[30, "fixture_count"] == 1  # still team 3 at v = 3


def test_late_joiner():
    assert 40 not in panel(history(), 1, 4).index
    assert 40 in panel(history(), 1, 5).index


def test_inactive_player():
    data = history()
    data.loc[data["opta_code"] == 20, "minutes"] = 0
    result = panel(data, 1, 4)
    assert not result.loc[20, "active"]
    assert result.loc[10, "active"]


def test_no_look_ahead():
    before = panel(history(), 2, 5)  # v = 3
    data = history()
    later = data["gameweek_id"] > 3
    data.loc[later, ["total_points", "minutes", "ict_index", "value"]] = 999
    after = panel(data, 2, 5)
    outcome = ["actual", "minutes_actual"]
    pd.testing.assert_frame_equal(before.drop(columns=outcome), after.drop(columns=outcome))


def features():
    return pd.DataFrame(
        [(season, gameweek, 1, gameweek * 90, gameweek, 1.0)
         for season in (24, 25) for gameweek in range(1, 11)],
        columns=["season_id", "gameweek_id", "opta_code", "minutes_season_total",
                 "pts_season_total", "pts_target_h3"],
    )


def test_purged_training_rows():
    rows = production.train_rows(features(), season=25, v=8, horizon=3)
    assert rows.loc[rows["season_id"] == 25, "gameweek_id"].max() == 5
    assert (rows["season_id"] == 24).sum() == 10
    unpurged = production.train_rows(features(), season=25, v=8, horizon=3, purge=False)
    assert unpurged.loc[unpurged["season_id"] == 25, "gameweek_id"].max() == 7


def test_latest_row_per_player():
    data = pd.concat([features(), features().query("season_id == 25 and gameweek_id == 8")
                      .assign(minutes_season_total=9999)])
    rows = production.test_rows(data, season=25, v=8)
    assert rows[["gameweek_id", "minutes_season_total"]].values.tolist() == [[8, 9999]]


def test_fingerprint_changes_with_content():
    base = (28906, 170, 2537, 28000, 33000)
    assert production.fingerprint(base) == production.fingerprint(base)
    assert len(production.fingerprint(base)) == 8
    assert production.fingerprint((*base[:-1], 33001)) != production.fingerprint(base)


def test_table_name_is_validated():
    assert production.check_table("processed.player_gw_features")
    with pytest.raises(ValueError):
        production.check_table("processed.x; drop table y")


def test_attach_fills_few_missing_and_raises_on_many():
    base = pd.DataFrame({"season_id": 25, "target_gw": 12, "opta_code": range(200)})
    predictions = base.assign(horizon=1, predicted_points=2.0)
    assert attach(base, predictions.iloc[1:], "p", 1)["p"].iloc[0] == 0.0
    with pytest.raises(ValueError):
        attach(base, predictions.iloc[3:], "p", 1)
