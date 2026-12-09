"""Reading NDBC (National Data Buoy Center) realtime files.

Each file is plain text: two header lines starting with "#" (column names, then units),
then one row per reading, newest first, covering the last 45 days. The first five
columns are the reading time in UTC: YY MM DD hh mm.
"""

from datetime import UTC, datetime


def _reading_time(line: str) -> datetime:
    year, month, day, hour, minute = (int(v) for v in line.split()[:5])
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def newest_observation(text: str) -> datetime:
    """Return the time of the newest reading in an NDBC realtime file, as a UTC datetime."""
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        return _reading_time(line)
    raise ValueError("no data rows found")


def keep_recent(text: str, since: datetime) -> str:
    """Return the file with only the header lines and readings taken at or after `since`.

    The 45-day file repeats readings already loaded on earlier runs; keeping only recent
    rows avoids storing each reading about 1,000 times. The headers stay, so the result is
    still a complete, valid NDBC file.
    """
    kept = []
    for line in text.splitlines():
        if line.startswith("#"):
            kept.append(line)
        elif line.strip() and _reading_time(line) >= since:
            kept.append(line)
    return "\n".join(kept) + "\n"
