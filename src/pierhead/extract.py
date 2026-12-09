"""Pull every source and return the raw responses in one shared shape."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx

from pierhead import http, ndbc
from pierhead.sources import SOURCES, Source

log = logging.getLogger(__name__)

# NDBC files hold 45 days; keep only this much per pull. Back-to-back hourly runs overlap by
# 23 hours, so up to a day of failed runs leaves no gap. Staging removes the repeats.
NDBC_KEEP = timedelta(hours=24)


@dataclass(frozen=True)
class RawPull:
    """One source's response as received (NDBC files trimmed to recent rows), plus when and
    where it came from."""

    source: str
    url: str
    fetched_at: datetime
    payload: bytes


def pull_all(
    client: httpx.Client, sources: list[Source] = SOURCES
) -> tuple[list[RawPull], list[str]]:
    """Pull every source. Returns (successful pulls, names of sources that failed).

    One failing source never stops the others. Every pull in a run shares one fetched_at,
    so a run's rows can be grouped together later.
    """
    fetched_at = datetime.now(UTC)
    pulls, failed = [], []
    for source in sources:
        try:
            payload = http.get(client, source.url)
            if source.format == "ndbc_text":
                trimmed = ndbc.keep_recent(payload.decode(), since=fetched_at - NDBC_KEEP)
                payload = trimmed.encode()
        # Download errors, and files that can't be read (ValueError covers a garbled
        # buoy file or an HTML error page), only fail this one source.
        except (http.FetchError, httpx.HTTPError, ValueError) as error:
            log.error("%s failed: %s", source.name, error)
            failed.append(source.name)
            continue
        pulls.append(RawPull(source.name, source.url, fetched_at, payload))
    return pulls, failed
