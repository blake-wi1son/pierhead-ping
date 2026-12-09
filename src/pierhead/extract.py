"""Pull every source and return the raw responses in one shared shape.

Try it from the repo root:
    .venv/bin/python -m pierhead.extract
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from pierhead import http
from pierhead.sources import SOURCES, Source

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RawPull:
    """One source's response, exactly as received, plus when and where it came from."""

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
        except (http.FetchError, httpx.HTTPError) as error:
            log.error("%s failed: %s", source.name, error)
            failed.append(source.name)
            continue
        pulls.append(RawPull(source.name, source.url, fetched_at, payload))
    return pulls, failed


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    with http.make_client() as client:
        pulls, failed = pull_all(client)
    for pull in pulls:
        print(f"{pull.source:12} {len(pull.payload) / 1024:5.0f} KB")
    if failed:
        raise SystemExit(f"{len(failed)} of {len(SOURCES)} sources failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
