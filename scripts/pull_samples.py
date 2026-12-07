"""
Pull one sample from each Pierhead Ping source, save it, and report how fresh it is.
Run from the repo root:
    python3 scripts/pull_samples.py
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

# The National Weather Service asks every client to identify itself with a User-Agent.
USER_AGENT = "pierhead-ping/0.1 (https://github.com/blake-wi1son/pierhead-ping)"
OUT_DIR = Path("data/samples")

# NWS  = National Weather Service (forecasts and warnings, JSON API at api.weather.gov)
# NDBC = National Data Buoy Center (measured conditions, plain-text files, 45-day rolling window)
SOURCES = {
    # Hourly forecast for the grid square covering the Grand Haven pier.
    # GRR = the NWS Grand Rapids office; 21,50 = the grid square's x,y position.
    "nws_grid": "https://api.weather.gov/gridpoints/GRR/21,50",
    # Active warnings (gale, small craft, beach hazards) for marine zone LMZ846,
    # the stretch of Lake Michigan off Grand Haven.
    "nws_alerts": "https://api.weather.gov/alerts/active?zone=LMZ846",
    # Muskegon buoy, 10 mi north of the pier: measured waves and water temperature.
    "ndbc_45161": "https://www.ndbc.noaa.gov/data/realtime2/45161.txt",
    # Holland buoy, 11 mi south: waves and wind. Removed from the water for winter.
    "ndbc_45029": "https://www.ndbc.noaa.gov/data/realtime2/45029.txt",
    # Muskegon Coast Guard station (on land), 12.5 mi north: wind, gusts, pressure.
    "ndbc_mkgm4": "https://www.ndbc.noaa.gov/data/realtime2/MKGM4.txt",
    # Holland water-level station (on land), 20 mi south: wind, gusts, pressure.
    "ndbc_hlnm4": "https://www.ndbc.noaa.gov/data/realtime2/HLNM4.txt",
}


def fetch(url: str) -> bytes:
    """GET a URL with our User-Agent and return the raw response body.

    urlopen raises an HTTPError for 4xx/5xx responses, so if this returns, the status was OK.
    """
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30) as response:
        return response.read()


def save(name: str, body: bytes, fetched_at: datetime) -> Path:
    """Write the raw body to data/samples/, unchanged, and return the file path.

    The file name carries the source and the pull time (UTC), e.g.
    nws_grid_20261206T1500Z.json, so every pull is its own traceable record.
    """
    stamp = fetched_at.strftime("%Y%m%dT%H%MZ")
    ext = "json" if name.startswith("nws_") else "txt"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{name}_{stamp}.{ext}"
    path.write_bytes(body)
    return path


def newest_ndbc_observation(text: str) -> datetime:
    """Return the timestamp of the newest row in an NDBC realtime file, as a UTC datetime.

    Header lines start with "#", the newest row comes first, and the first
    5 columns are YY MM DD hh mm in UTC.
    """
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        year, month, day, hour, minute = (int(v) for v in line.split()[:5])
        return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
    raise ValueError("no data rows found")


def hours_ago(then: datetime, now: datetime) -> str:
    return f"{(now - then).total_seconds() / 3600:.1f} h ago"


def describe(name: str, body: bytes, fetched_at: datetime) -> str:
    """One-line freshness summary for a source."""
    if name == "nws_grid":
        issued = datetime.fromisoformat(json.loads(body)["properties"]["updateTime"])
        return f"issued {issued:%Y-%m-%d %H:%M} UTC ({hours_ago(issued, fetched_at)})"
    if name == "nws_alerts":
        events = [f["properties"]["event"] for f in json.loads(body)["features"]]
        return f"{len(events)} active: {', '.join(events) or 'none'}"
    newest = newest_ndbc_observation(body.decode())
    return f"newest {newest:%Y-%m-%d %H:%M} UTC ({hours_ago(newest, fetched_at)})"


def main() -> None:
    fetched_at = datetime.now(timezone.utc)
    failed = []

    for name, url in SOURCES.items():
        # One broken source must not stop the others from being pulled.
        try:
            body = fetch(url)
            save(name, body, fetched_at)
            print(f"{name:12} {len(body) / 1024:4.0f} KB  {describe(name, body, fetched_at)}")
        except Exception as error:
            failed.append(name)
            print(f"{name:12} FAILED: {error}")

    # Exit non-zero so a scheduler (cron, Cloud Run) records the run as failed.
    if failed:
        sys.exit(f"{len(failed)} of {len(SOURCES)} sources failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
