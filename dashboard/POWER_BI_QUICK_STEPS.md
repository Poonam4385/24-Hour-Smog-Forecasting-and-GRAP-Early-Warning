# Native Power BI Desktop — quick build (manual, not a PBIX)
Import both CSVs in this folder using Get Data > Text/CSV:
- PowerBI_City_Daily.csv (observed today + next-day 24h forecast proxy)
- PowerBI_Station_Forecast.csv (next-day station details)
In Model view link CityDateKey one-to-many from city daily to station forecast. Set ReportDate to Date; Latitude and Longitude to Decimal Number and their geographic data categories. Coordinates are approximate city centres, not sensor positions. Set report date to 2019-11-03 and city to Delhi for replay.
Add date and city slicers. Use cards for ObservedAQI, NAAQSBreaches, ReportingStations, SevereHotspots, SensorUptime, DominantPollutant; use a map with latitude/longitude and observed AQI, and a table of station forecasts with StationId, pm_pred, pred_aqi, p_sev. Filter to one date/city for cards. Create a trend over ReportDate with ObservedAQI and PredictedAQIProxy.
For dynamic severe cutoff and GRAP thresholds, use numeric what-if parameters and measures, referring to PRD_PowerBI_reference.txt. The CSV SevereHotspots uses the fixed fitted 24h cutoff. Forecast AQI is a PM2.5-only proxy. Save as ICCC_Monitor.pbix, export PDF, and validate against the actual HTML/SQL results.
This import pack is not a native PBIX and does not certify the user-built visuals or parameter measures.
