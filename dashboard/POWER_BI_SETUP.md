# Smart City ICCC command monitor — implementation specification
Status: design only, no PBIX or verified dashboard PDF yet.
Connect Power BI Desktop to PostgreSQL after executing warehouse scripts.
Import analytics.mv_city_daily, analytics.mv_forecast_daily, analytics.mv_sensor_health,
analytics.mv_hourly_aqi, env.daily_aqi_summaries, env.cities, env.monitoring_stations.
Use a city/station dimension, a disconnected Report Date slicer and a forecast date field.
Report date: 3 Nov 2019. Forecast basis: next day only (24h issue horizon).
Add parameter slicers Stage I (201), II (301), III (401), IV (451) and severe threshold.
Map: city bubble sized by station count; colour based on the selected observed/forecast AQI.
Command page: latest AQI, NAAQS breach count / reporting stations, predicted severe hotspots,
dominant pollutant, sensor uptime and GRAP simulation stage.
Detail: date/hour trend of computed AQI and forecast, pollutant signatures, data quality and SHAP drivers.
Reconcile all KPIs with SQL on two selected dates before PDF export.
Research and education prototype built on public CPCB data. Not an official CPCB or CAQM advisory.
GRAP stages shown are a simulation, official jurisdiction Delhi-NCR.
