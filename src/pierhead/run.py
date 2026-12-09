"""The hourly job: pull every source and land it in BigQuery.

Run from the repo root:
    .venv/bin/python -m pierhead.run
"""

import logging

from google.cloud import bigquery

from pierhead import http
from pierhead.extract import pull_all
from pierhead.load import PROJECT, TABLE, load
from pierhead.sources import SOURCES

log = logging.getLogger("pierhead")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request is noise

    with http.make_client() as client:
        pulls, failed = pull_all(client)

    # Land whatever succeeded, even if some sources failed.
    if pulls:
        rows = load(bigquery.Client(project=PROJECT), pulls)
        sizes = ", ".join(f"{p.source} {len(p.payload) / 1024:.0f} KB" for p in pulls)
        log.info("loaded %d rows into %s (%s)", rows, TABLE, sizes)

    # Exit non-zero so the scheduler records the run as failed.
    if failed:
        raise SystemExit(f"{len(failed)} of {len(SOURCES)} sources failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
