"""Rules applied on top of model predictions."""

import numpy as np
import pandas as pd

# A player with no fixture scores 0. Two matches are worth about 1.8 because of
# rotation (season 25 within-player ratio 1.90, 95% interval 1.63 to 2.16).
BLANK_MULTIPLIER = 0.0
SINGLE_MULTIPLIER = 1.0
DOUBLE_MULTIPLIER = 1.8
TRIPLE_MULTIPLIER = 2.5  # three or more

GONE_STATUSES = ("u", "n")  # left the club or the league, not eligible


def fixture_multiplier(fixture_count):
    """Multiplier for a fixture count; accepts a scalar or a pandas Series."""
    count = np.asarray(fixture_count)
    result = np.select(
        [count == 0, count == 1, count == 2, count >= 3],
        [BLANK_MULTIPLIER, SINGLE_MULTIPLIER, DOUBLE_MULTIPLIER, TRIPLE_MULTIPLIER],
        default=np.nan,
    )
    if isinstance(fixture_count, pd.Series):
        return pd.Series(result, index=fixture_count.index, name=fixture_count.name)
    return float(result)


def availability_multiplier(status: pd.Series, chance: pd.Series, horizon: int) -> pd.Series:
    """Multiplier for a player's status and chance of playing (percent).

    FPL's chance refers to the next gameweek only, and realised points scale with it
    there, so it applies at horizon 1. A player who is gone scores 0 at every horizon.
    """
    result = pd.Series(1.0, index=status.index)
    if horizon == 1:
        result = (pd.to_numeric(chance).astype(float) / 100).fillna(1.0)
    return result.mask(status.isin(GONE_STATUSES), 0.0)
