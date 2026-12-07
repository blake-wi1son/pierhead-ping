# ADR 01: Data sources and big-wave thresholds

- **Date:** 2026-12-06

## Context

Pierhead Ping alerts when big waves are coming to the Grand Haven pier. That needs three things:
a forecast of waves at the pier, official warnings, and measurements to check forecasts and alerts
against. It also needs a definition of "big" that's backed by data, not a guess.

Constraints: free sources only, no hardware, a budget of about $0–3/month.

## Decision

### Sources

| Source | What it gives | Format / cadence |
|---|---|---|
| NWS (National Weather Service) forecast for the pier's grid square (`GRR/21,50`) | Wave height, period, direction; wind speed, gust, direction; about 7 days ahead | JSON; updated at irregular times, a few times a day |
| NWS alerts for the waters off Grand Haven (marine zone `LMZ846`) | Gale/storm warnings, small craft advisories | JSON; when issued |
| Muskegon buoy, 10 mi N (NDBC station `45161`) | Measured waves, water temperature | Text; hourly |
| Holland buoy, 11 mi S (NDBC station `45029`) | Measured waves, wind | Text; every 10 min; **April to early November only** |
| Muskegon and Holland shore stations, on land (NDBC stations `MKGM4`, `HLNM4`) | Measured wind, gusts, pressure | Text; every 6–10 min; year-round |

NDBC is the National Data Buoy Center. The grid square and marine zone come from the NWS `/points`
lookup for the pierhead. They never change, so they're stored as reference data and not looked up
on each run.

### Polling and raw storage

- **Poll every hour.** The forecast API serves only the latest forecast and overwrites earlier
  ones, so a forecast that isn't captured is gone for good. Updates come at irregular times, often
  more frequently before storms. "Go now" alerts also need current buoy and wind readings, which
  is why the buoy files are pulled hourly too, not daily.
- **NWS responses are stored whole, exactly as received** (about 200 KB per pull, about 2 GB/year,
  inside BigQuery's 10 GB free storage). Unused fields cost pennies to keep, and a past forecast
  can't be fetched again later.
- **Each buoy and station pull keeps only its newest 24 hours of rows.** NDBC files always contain
  the last 45 days, so loading the whole file every hour would store each reading about 1,000
  times (about 11 GB/year). With the 24-hour cut:
  - The warehouse still builds up the **full history**: each hourly pull adds the newest hour,
    and staging removes the repeats.
  - Back-to-back pulls overlap by 23 hours, so up to a day of failed runs leaves no gap.
  - After a longer outage, one manual run with a wider window (up to 45 days) fills the gap.

### What counts as big

Analysis of 5 years (2021–2025) of hourly measurements, using the highest reading in each hour,
with hours above the threshold grouped into events when gaps are 3 hours or less:

| Threshold (significant wave height) | Events per year, Muskegon buoy | In daylight |
|---|---|---|
| 6 ft | 30 | about 16 |
| **8 ft → "Big waves" alert** | **10** | **about 5** |
| **10 ft → "Don't miss this" alert** | **2.6** | **about 1** |

For reference: the median hour is 1.2 ft, the 99th percentile is 7.5 ft, and the 5-year maximum is
11.9 ft (Muskegon buoy) / 12.3 ft (Holland buoy). Individual waves run about 1.5–2× the
significant height, so a 10 ft event sends 15–20 ft waves at the pier. 6 ft was rejected: about
one alert a week in winter is too many to keep paying attention to.

## Consequences

- **There's no sensor at the pier.** Measurements are a stand-in. April to November, the two buoys
  bracket the pier (Muskegon 10 mi N, Holland 11 mi S). In winter, only the Muskegon buoy reports,
  and not every year.
- **Winter is big-wave season, and also when measurements are thinnest.** The Muskegon buoy
  recorded 12 events of 8 ft+ in January and none in July over five years, from about a third as
  many winter hours of data. In winter, alerts rely on the forecast and NWS warnings, and
  verification against buoys is partial. The dashboard shows which sources were available.
- **Freshness is checked per source** using the newest observation (NDBC) or forecast issue time
  (NWS), never the HTTP status. A buoy out for the season still returns `200 OK` with old data.
- **The hourly maximum slightly favors the Holland buoy,** since it reports 6 times an hour vs
  once for the Muskegon buoy. This is accepted because alerts are about peaks.
- **Data quality rules for staging:**
  - Missing values are `MM` in realtime files but `99.00` in history files.
  - Units differ: meters and km/h (NWS), meters and m/s (NDBC).
  - All times are UTC.
  - NWS values cover intervals (`start/PT6H`) and must be expanded to hourly rows.
