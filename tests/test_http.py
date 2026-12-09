"""The retry rules, tested against a fake server: no network, no real waiting."""

import httpx
import pytest

from pierhead import http

URL = "https://example.test/data"


def fake_server(*responses):
    """A client whose server answers with the given status codes (or errors), in order."""
    calls = []
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer, content=b"wave data")

    return http.make_client(transport=httpx.MockTransport(handler)), calls


def no_wait(seconds: float) -> None:
    pass


def test_success_returns_the_body():
    client, calls = fake_server(200)
    assert http.get(client, URL, sleep=no_wait) == b"wave data"
    assert len(calls) == 1


def test_sends_our_user_agent():
    client, calls = fake_server(200)
    http.get(client, URL, sleep=no_wait)
    assert calls[0].headers["User-Agent"] == http.USER_AGENT


def test_server_error_is_retried_then_succeeds():
    client, calls = fake_server(503, 200)
    assert http.get(client, URL, sleep=no_wait) == b"wave data"
    assert len(calls) == 2


def test_network_error_is_retried():
    client, calls = fake_server(httpx.ConnectTimeout("slow"), 200)
    assert http.get(client, URL, sleep=no_wait) == b"wave data"
    assert len(calls) == 2


def test_not_found_fails_immediately_without_retrying():
    client, calls = fake_server(404)
    with pytest.raises(httpx.HTTPStatusError):
        http.get(client, URL, sleep=no_wait)
    assert len(calls) == 1


def test_gives_up_after_max_attempts():
    client, calls = fake_server(*[503] * http.MAX_ATTEMPTS)
    with pytest.raises(http.FetchError, match="HTTP 503 after 3 attempts"):
        http.get(client, URL, sleep=no_wait)
    assert len(calls) == http.MAX_ATTEMPTS


def test_waits_grow_but_stay_within_the_backoff_limit():
    waits = []
    client, _ = fake_server(503, 503, 200)
    http.get(client, URL, sleep=waits.append)
    assert len(waits) == 2
    assert 0 <= waits[0] <= 1.0  # first wait: up to 1 s
    assert 0 <= waits[1] <= 2.0  # second wait: up to 2 s
