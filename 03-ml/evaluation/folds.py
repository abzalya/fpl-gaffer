"""Pinned evaluation folds. A fold is (season_id, target gameweek).

Rule: selection folds may be used to design. Holdout folds are reported once,
after the design is frozen, and are never tuned on.
"""

SELECTION = [(25, gw) for gw in range(12, 32)]
HOLDOUT_25 = [(25, gw) for gw in range(32, 38)]

# Seasons after 25 join the holdout from this gameweek on.
FIRST_LATER_GW = 4


def holdout_folds(completed: dict[int, int]) -> list[tuple[int, int]]:
    """HOLDOUT_25 plus completed gameweeks of later seasons.

    completed maps season_id to its last completed gameweek.
    """
    later = [
        (season, gw)
        for season, last in sorted(completed.items())
        if season > 25
        for gw in range(FIRST_LATER_GW, last + 1)
    ]
    return HOLDOUT_25 + later
