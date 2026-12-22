# In-process TTL cache for the database loaders
# Version: 1.0.0

import threading
import time
from functools import wraps

import pandas as pd


def ttl_cache(seconds: float):
    """Cache the result of a function without arguments for `seconds`.

    Exceptions and empty DataFrames are not cached. Concurrent callers share one load.
    """
    def decorator(func):
        lock = threading.Lock()
        entry = None  # (expires_at, value)

        @wraps(func)
        def wrapper():
            nonlocal entry
            with lock:
                if entry is not None and time.monotonic() < entry[0]:
                    return entry[1]
                value = func()
                if not (isinstance(value, pd.DataFrame) and value.empty):
                    entry = (time.monotonic() + seconds, value)
                return value

        def clear():
            nonlocal entry
            with lock:
                entry = None

        wrapper.clear = clear
        return wrapper

    return decorator
