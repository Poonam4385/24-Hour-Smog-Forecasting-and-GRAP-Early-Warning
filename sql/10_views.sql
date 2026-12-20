CREATE MATERIALIZED VIEW analytics.mv_forecast_daily AS
WITH d AS (
    SELECT f.station_id, s.station_name, c.city_id, c.city_name, c.latitude, c.longitude,
           f.target_time::date                                         AS target_date,
           AVG(f.pm25_pred)                                            AS mean_pm25_pred,
           MAX(f.pm25_pred)                                            AS max_pm25_pred,
           MAX(f.p_very_poor_plus)                                     AS max_p_very_poor_plus,
           MAX(f.p_severe)                                             AS max_p_severe,
           (ARRAY_AGG(f.driver_family_1 ORDER BY f.p_severe DESC))[1]  AS main_driver_family
    FROM env.aqi_forecasts f
    JOIN env.monitoring_stations s USING (station_id)
    JOIN env.cities c USING (city_id)
    WHERE f.horizon_h = 24 AND f.model_version = 'lgbm_v1'
    GROUP BY f.station_id, s.station_name, c.city_id, c.city_name, c.latitude, c.longitude,
             f.target_time::date
)
SELECT d.*,
       -- PM2.5-based predicted AQI for the target day (labelled as such on the dashboard)
       ROUND(LEAST(500, b.aqi_lo + (LEAST(d.mean_pm25_pred, b.conc_hi) - b.conc_lo)
                        * (b.aqi_hi - b.aqi_lo) / (b.conc_hi - b.conc_lo)))  AS pred_aqi_pm25
FROM d
JOIN ref.aqi_breakpoints b
  ON b.pollutant = 'PM2.5' AND d.mean_pm25_pred >= b.conc_lo
 AND (d.mean_pm25_pred < b.conc_hi OR b.band = 6);
CREATE UNIQUE INDEX ON analytics.mv_forecast_daily (station_id, target_date);
 
CREATE MATERIALIZED VIEW analytics.mv_station_latest AS
SELECT DISTINCT ON (h.station_id) h.station_id, s.station_name, c.city_name,
       h.measured_at AS latest_hour, h.aqi, h.prominent_pollutant
FROM analytics.mv_hourly_aqi h
JOIN env.monitoring_stations s USING (station_id)
JOIN env.cities c USING (city_id)
WHERE h.aqi IS NOT NULL
ORDER BY h.station_id, h.measured_at DESC;
CREATE UNIQUE INDEX ON analytics.mv_station_latest (station_id);
