import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import pytest

import cache
from cache import ttl_cache


def counted(results):
    calls = []

    @ttl_cache(300)
    def load():
        calls.append(1)
        result = results[min(len(calls), len(results)) - 1]
        if isinstance(result, Exception):
            raise result
        return result

    return load, calls


def test_one_load_under_concurrent_callers():
    calls = []
    barrier = threading.Barrier(8)

    @ttl_cache(300)
    def load():
        calls.append(1)
        time.sleep(0.1)
        return object()

    def call(_):
        barrier.wait()
        return load()

    with ThreadPoolExecutor(8) as pool:
        values = list(pool.map(call, range(8)))

    assert len(calls) == 1
    assert len(set(map(id, values))) == 1


def test_expiry(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(cache.time, "monotonic", lambda: now[0])
    load, calls = counted([1, 2])

    assert load() == 1
    now[0] += 299
    assert load() == 1
    now[0] += 1
    assert load() == 2
    assert len(calls) == 2


def test_exceptions_are_not_cached():
    load, calls = counted([RuntimeError("down"), 1])
    with pytest.raises(RuntimeError):
        load()
    assert load() == 1
    assert load() == 1
    assert len(calls) == 2


def test_empty_frames_are_not_cached():
    load, calls = counted([pd.DataFrame(), pd.DataFrame({"a": [1]})])
    assert load().empty
    assert not load().empty
    assert not load().empty
    assert len(calls) == 2


def test_clear():
    load, calls = counted([1, 2])
    assert load() == 1
    load.clear()
    assert load() == 2
