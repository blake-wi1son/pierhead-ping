# Pierhead Ping

Alerts for the best moments at the Grand Haven pier: **big waves** and **great sunsets**.

An analytics engineering project that pulls free weather and lake data every hour, models it in
BigQuery with dbt, and emails a heads-up before a big-wave day or a promising sunset.

**Status:** Exploring the data sources.

## Planned stack
- **Sources:** National Weather Service forecasts and alerts, NOAA NDBC buoys and shore stations, Open-Meteo cloud forecasts
- **Extract:** Python on a Google Cloud Run Job, scheduled hourly
- **Warehouse + transform:** BigQuery + dbt
- **Alerts:** email
- **Dashboard:** Streamlit
