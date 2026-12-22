import asyncio

import httpx
import pytest
from tenacity import wait_none

from pipeline import fetch


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(fetch._get_json.retry, "wait", wait_none())


def run(outcomes):
    """Fetch one player; each request consumes the next outcome. Returns (result, request count)."""
    calls = []

    def handler(request):
        outcome = outcomes[min(len(calls), len(outcomes) - 1)]
        calls.append(request)
        if isinstance(outcome, type):
            raise outcome("boom", request=request)
        return httpx.Response(outcome, json={"ok": True})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await fetch.fetch_all_player_details(client, [1])

    [result] = asyncio.run(go())
    return result, len(calls)


@pytest.mark.parametrize("first", [httpx.ReadTimeout, httpx.ConnectError, 429, 500])
def test_transient_failure_then_success_is_retried(first):
    assert run([first, 200]) == ({"ok": True}, 2)


def test_404_is_not_retried():
    result, calls = run([404, 200])
    assert isinstance(result, httpx.HTTPStatusError)
    assert calls == 1


def test_503_three_times_ends_as_exception_in_result_list():
    result, calls = run([503])
    assert isinstance(result, httpx.HTTPStatusError)
    assert result.response.status_code == 503
    assert calls == 3
