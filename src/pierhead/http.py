"""HTTP GET with the timeout and retry rules every source shares."""

import logging
import random
import time
from collections.abc import Callable

import httpx

# The National Weather Service asks every client to identify itself with a User-Agent.
USER_AGENT = "pierhead-ping/0.1 (https://github.com/blake-wi1son/pierhead-ping)"
# Retry budget: worst case per source is 3 attempts x 5 s + about 3 s of waiting = 18 s, so
# 6 sources fit in about 110 s, leaving time for dbt and alerts inside the job's 3-minute limit.
# Normal responses take under 2 s; a slow one usually succeeds on the next attempt.
TIMEOUT_SECONDS = 5
MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 1.0

# Worth retrying: the server is busy (429) or having trouble (5xx). Any other 4xx means the
# request itself is wrong (e.g. 404, a bad URL), and asking again won't help.
RETRY_STATUSES = {429, 500, 502, 503, 504}

log = logging.getLogger(__name__)


class FetchError(Exception):
    """A URL still failed after every retry."""


def make_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """An HTTP client with our User-Agent and timeout. Tests pass a fake transport."""
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
        follow_redirects=True,
        transport=transport,
    )


def get(client: httpx.Client, url: str, sleep: Callable[[float], None] = time.sleep) -> bytes:
    """GET a URL and return the response body, retrying temporary failures.

    Waits between attempts grow exponentially (about 1 s, then about 2 s), each randomized
    ("jitter") so many clients retrying at once don't all hit a recovering server together.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.get(url)
        except httpx.TransportError as error:  # timeouts, DNS failures, dropped connections
            problem = type(error).__name__
        else:
            if response.status_code not in RETRY_STATUSES:
                response.raise_for_status()  # 404 and other 4xx: fail now, no retry
                return response.content
            problem = f"HTTP {response.status_code}"

        if attempt == MAX_ATTEMPTS:
            raise FetchError(f"{url}: {problem} after {MAX_ATTEMPTS} attempts")
        delay = random.uniform(0, BACKOFF_BASE_SECONDS * 2 ** (attempt - 1))
        log.warning("%s: %s, retrying in %.1f s", url, problem, delay)
        sleep(delay)

    raise AssertionError("unreachable")
