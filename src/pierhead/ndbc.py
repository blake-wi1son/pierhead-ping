"""Reading NDBC (National Data Buoy Center) realtime files.

Each file is plain text: two header lines starting with "#" (column names, then units),
then one row per reading, newest first, covering the last 45 days. The first five
columns are the reading time in UTC: YY MM DD hh mm.
"""

from datetime import UTC, datetime


def newest_observation(text: str) -> datetime:
    """Return the time of the newest reading in an NDBC realtime file, as a UTC datetime."""
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        year, month, day, hour, minute = (int(v) for v in line.split()[:5])
        return datetime(year, month, day, hour, minute, tzinfo=UTC)
    raise ValueError("no data rows found")
