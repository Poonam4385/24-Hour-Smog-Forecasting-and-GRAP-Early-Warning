-- Query 6: episode onsets and early-warning lead-time reliability
WITH params AS (SELECT 'lgbm_v1'::text AS model_version),
h AS (
    SELECT station_id, measured_at, aqi,
           BOOL_OR(aqi >= 301) OVER (PARTITION BY station_id ORDER BY measured_at
                RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS bad_prev_24h
    FROM analytics.mv_hourly_aqi
    WHERE aqi IS NOT NULL
),
onsets AS (
    SELECT station_id, measured_at AS onset_at, aqi AS onset_aqi
    FROM h
    WHERE aqi >= 301 AND NOT COALESCE(bad_prev_24h, FALSE)
),
checked AS (
    SELECT o.station_id, o.onset_at, f.horizon_h,
           (f.alert_level IN ('Very Poor+', 'Severe')) AS warned
    FROM onsets o
    JOIN env.aqi_forecasts f
      ON f.station_id = o.station_id AND f.target_time = o.onset_at
    CROSS JOIN params p
    WHERE f.model_version = p.model_version
)
SELECT horizon_h,
       COUNT(*)                                AS onsets_with_forecast,
       SUM(warned::int)                        AS onsets_warned,
       ROUND(100.0 * AVG(warned::int), 1)      AS lead_time_reliability_pct
FROM checked
GROUP BY horizon_h
ORDER BY horizon_h DESC;
 
-- Query 7: forecast accuracy by city and season (24 h horizon)
WITH f AS (
    SELECT c.city_name, f.target_time, f.pm25_pred, f.pm25_actual,
           CASE WHEN EXTRACT(MONTH FROM f.target_time) IN (12, 1, 2) THEN 'Winter'
                WHEN EXTRACT(MONTH FROM f.target_time) IN (3, 4, 5)  THEN 'Pre-monsoon'
                WHEN EXTRACT(MONTH FROM f.target_time) IN (6, 7, 8, 9) THEN 'Monsoon'
                ELSE 'Post-monsoon' END AS season
    FROM env.aqi_forecasts f
    JOIN env.monitoring_stations s USING (station_id)
    JOIN env.cities c USING (city_id)
    WHERE f.horizon_h = 24 AND f.model_version = 'lgbm_v1' AND f.pm25_actual IS NOT NULL
),
g AS (
    SELECT f.*, AVG(pm25_actual) OVER (PARTITION BY city_name, season) AS mean_actual
    FROM f
)
SELECT city_name, season, COUNT(*) AS n,
       ROUND(SQRT(AVG((pm25_pred - pm25_actual) ^ 2))::numeric, 1)  AS rmse,
       ROUND(AVG(ABS(pm25_pred - pm25_actual))::numeric, 1)        AS mae,
       ROUND((1 - SUM((pm25_pred - pm25_actual) ^ 2)
                / NULLIF(SUM((pm25_actual - mean_actual) ^ 2), 0))::numeric, 3) AS r2
FROM g
GROUP BY city_name, season
ORDER BY city_name, season;
