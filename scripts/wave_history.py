"""
Summarize 5 years of measured wave heights near Grand Haven
to decide what counts as a "big wave" day.
Run from the repo root:
    python3 scripts/wave_history.py
"""

import gzip
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

USER_AGENT = "pierhead-ping/0.1 (https://github.com/blake-wi1son/pierhead-ping)"
OUT_DIR = Path("data/history")
YEARS = range(2021, 2026)
LOCAL = ZoneInfo("America/Detroit")
METERS_TO_FEET = 3.28084

# NDBC (National Data Buoy Center) buoys on either side of the pier.
STATIONS = {
    "45161": "Muskegon buoy, 10 mi N",
    "45029": "Holland buoy, 11 mi S",
}

# Wave heights (ft) to test as a "big wave" threshold.
THRESHOLDS_FT = [4, 6, 8, 10, 12]

# Hours above a threshold belong to the same event unless separated by a longer gap than this.
EVENT_GAP = timedelta(hours=3)

# Rough daylight window for watching from the pier. Real sunrise/sunset comes later.
DAYLIGHT_HOURS = range(9, 17)


def download(station: str, year: int) -> bytes:
    """Return one yearly history file, downloading it only if it isn't saved yet."""
    path = OUT_DIR / f"{station}h{year}.txt.gz"
    if not path.exists():
        url = f"https://www.ndbc.noaa.gov/data/historical/stdmet/{station}h{year}.txt.gz"
        request = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=60) as response:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            path.write_bytes(response.read())
    return gzip.decompress(path.read_bytes())


def parse_wave_heights(text: str) -> list[tuple[datetime, float]]:
    """Return (observed_at UTC, wave height in meters) for every row with a valid reading.

    History files mark a missing wave height as 99.00, not "MM" like the realtime files.
    """
    readings = []
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        cols = line.split()
        wave_m = float(cols[8])  # WVHT column
        if wave_m >= 99:
            continue
        year, month, day, hour, minute = (int(v) for v in cols[:5])
        readings.append((datetime(year, month, day, hour, minute, tzinfo=UTC), wave_m))
    return readings


def hourly_max(readings: list[tuple[datetime, float]]) -> dict[datetime, float]:
    """Collapse readings to one value per hour (the highest), so stations that report
    every 10 minutes and stations that report hourly can be compared fairly."""
    by_hour: dict[datetime, float] = {}
    for observed_at, wave_m in readings:
        hour = observed_at.replace(minute=0)
        by_hour[hour] = max(by_hour.get(hour, 0), wave_m)
    return by_hour


def find_events(hours: dict[datetime, float], threshold_ft: float) -> list[list[datetime]]:
    """Group hours at or above the threshold into events (runs of hours with short gaps)."""
    big = sorted(h for h, m in hours.items() if m * METERS_TO_FEET >= threshold_ft)
    events: list[list[datetime]] = []
    for hour in big:
        if events and hour - events[-1][-1] <= EVENT_GAP:
            events[-1].append(hour)
        else:
            events.append([hour])
    return events


def percentile(sorted_values: list[float], pct: float) -> float:
    return sorted_values[int(len(sorted_values) * pct / 100)]


def main() -> None:
    for station, label in STATIONS.items():
        readings = []
        for year in YEARS:
            readings += parse_wave_heights(download(station, year).decode())
        hours = hourly_max(readings)
        feet = sorted(m * METERS_TO_FEET for m in hours.values())

        print(f"\n=== {station} ({label}), {YEARS[0]}-{YEARS[-1]} ===")
        print(f"raw readings: {len(readings):,}   hourly values: {len(hours):,}")

        months = Counter(h.astimezone(LOCAL).strftime("%b") for h in hours)
        order = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        print("hours of data by month: " + "  ".join(f"{m} {months.get(m, 0)}" for m in order))

        print(
            "wave height (ft): "
            + "  ".join(f"p{p} {percentile(feet, p):.1f}" for p in (50, 90, 95, 99))
            + f"  max {feet[-1]:.1f}"
        )

        print(f"{'threshold':>10} {'hours':>6} {'events':>7} {'per year':>9} {'in daylight':>12}")
        for threshold in THRESHOLDS_FT:
            events = find_events(hours, threshold)
            daylight = [
                e for e in events if any(h.astimezone(LOCAL).hour in DAYLIGHT_HOURS for h in e)
            ]
            n_hours = sum(len(e) for e in events)
            print(
                f"{threshold:>8} ft {n_hours:>6} {len(events):>7} "
                f"{len(events) / len(YEARS):>9.1f} {len(daylight):>12}"
            )

        events_by_month = Counter(
            e[0].astimezone(LOCAL).strftime("%b") for e in find_events(hours, 8)
        )
        print(
            "8 ft+ events by month: "
            + "  ".join(f"{m} {events_by_month[m]}" for m in order if events_by_month[m])
        )

        biggest = sorted(find_events(hours, 8), key=lambda e: -max(hours[h] for h in e))[:5]
        print("5 biggest events (local time):")
        for event in biggest:
            peak = max(event, key=lambda h: hours[h])
            print(
                f"  {peak.astimezone(LOCAL):%Y-%m-%d %H:%M}  "
                f"peak {hours[peak] * METERS_TO_FEET:4.1f} ft  "
                f"lasted {len(event)} h"
            )


if __name__ == "__main__":
    main()
