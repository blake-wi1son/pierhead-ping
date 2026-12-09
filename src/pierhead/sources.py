"""Every source Pierhead Ping pulls each hour.

NWS  = National Weather Service (forecasts and warnings, JSON API at api.weather.gov)
NDBC = National Data Buoy Center (measured conditions, plain-text files, 45-day rolling window)
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    format: str  # "json" or "ndbc_text"


SOURCES = [
    # Forecast for the grid square covering the Grand Haven pier.
    # GRR = the NWS Grand Rapids office; 21,50 = the grid square's x,y position.
    Source("nws_grid", "https://api.weather.gov/gridpoints/GRR/21,50", "json"),
    # Active warnings for marine zone LMZ846, the stretch of Lake Michigan off Grand Haven.
    Source("nws_alerts", "https://api.weather.gov/alerts/active?zone=LMZ846", "json"),
    # Muskegon buoy, 10 mi north of the pier: measured waves and water temperature.
    Source("ndbc_45161", "https://www.ndbc.noaa.gov/data/realtime2/45161.txt", "ndbc_text"),
    # Holland buoy, 11 mi south: waves and wind. Removed from the water for winter.
    Source("ndbc_45029", "https://www.ndbc.noaa.gov/data/realtime2/45029.txt", "ndbc_text"),
    # Muskegon Coast Guard station (on land), 12.5 mi north: wind, gusts, pressure.
    Source("ndbc_mkgm4", "https://www.ndbc.noaa.gov/data/realtime2/MKGM4.txt", "ndbc_text"),
    # Holland water-level station (on land), 20 mi south: wind, gusts, pressure.
    Source("ndbc_hlnm4", "https://www.ndbc.noaa.gov/data/realtime2/HLNM4.txt", "ndbc_text"),
]
