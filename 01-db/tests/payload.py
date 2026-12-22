# Synthetic FPL payload (built in Python because *.json is git-ignored).
#
# 3 clubs, 4 players, 4 gameweeks; GW1-2 finished, GW2 current.
# Club 1 has a double in GW2; club 3 is blank in GW1 and club 1 in GW3.
# Fixture 7 is unscheduled (event null).

# fixture id: (gameweek, home club, away club)
FIXTURES = {
    1: (1, 1, 2),
    2: (2, 1, 3),
    3: (2, 2, 1),
    4: (3, 3, 2),
    5: (4, 1, 2),
    6: (4, 3, 1),
    7: (None, 2, 3),
}
LAST_FINISHED_GW = 2

# player id: (club, element_type)
PLAYERS = {1: (1, 1), 2: (1, 3), 3: (2, 2), 4: (3, 4)}
OPTA_BASE = 900000  # far from real opta codes


def _is_played(gameweek):
    return gameweek is not None and gameweek <= LAST_FINISHED_GW


def club_summary(club: int) -> dict:
    """element-summary for a player of the given club."""
    fixtures, history = [], []
    for fixture_id, (gameweek, home, away) in FIXTURES.items():
        if club not in (home, away):
            continue
        is_home = club == home
        if _is_played(gameweek):
            history.append({
                "fixture": fixture_id, "round": gameweek, "was_home": is_home,
                "opponent_team": away if is_home else home,
                "team_h_score": 1, "team_a_score": 0, "total_points": 2, "minutes": 90, "value": 50,
            })
        else:
            fixtures.append({
                "id": fixture_id, "event": gameweek, "is_home": is_home,
                "difficulty": 3, "team_h": home, "team_a": away,
            })
    return {"fixtures": fixtures, "history": history}


def build_payload(year: int = 2026) -> dict:
    events = [
        {
            "id": gw,
            "deadline_time": f"{year}-{7 + gw:02d}-15T17:30:00Z",
            "finished": gw <= LAST_FINISHED_GW,
            "is_current": gw == LAST_FINISHED_GW,
            "is_next": gw == LAST_FINISHED_GW + 1,
            "average_entry_score": 50 if gw <= LAST_FINISHED_GW else 0,
        }
        for gw in range(1, 5)
    ]
    teams = [
        {"id": t, "code": 100 + t, "name": f"Club {t}", "short_name": f"C{t}", "strength": 3}
        for t in (1, 2, 3)
    ]
    elements = [
        {
            "id": pid, "code": OPTA_BASE + pid, "web_name": f"Player {pid}",
            "first_name": "Test", "second_name": f"Player {pid}",
            "team": club, "element_type": element_type, "status": "a", "now_cost": 50,
        }
        for pid, (club, element_type) in PLAYERS.items()
    ]
    return {
        "bootstrap": {"events": events, "teams": teams, "elements": elements},
        "players": {pid: club_summary(club) for pid, (club, _) in PLAYERS.items()},
    }
