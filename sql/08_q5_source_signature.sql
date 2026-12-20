WITH hourly AS (
    SELECT c.region, c.city_name, t.measured_at, t.pm25, t.pm10, t.no2, t.nox,
           CASE WHEN EXTRACT(MONTH FROM t.measured_at) IN (12, 1, 2)  THEN 'Winter'
                WHEN EXTRACT(MONTH FROM t.measured_at) IN (3, 4, 5)   THEN 'Pre-monsoon'
                WHEN EXTRACT(MONTH FROM t.measured_at) IN (6, 7, 8, 9) THEN 'Monsoon'
                ELSE 'Post-monsoon' END                                 AS season,
           t.pm25 / NULLIF(t.pm10, 0)                                    AS fine_ratio,
           t.no2  / NULLIF(t.nox, 0)                                     AS no2_nox_ratio
    FROM env.hourly_pollutant_telemetry t
    JOIN env.monitoring_stations s USING (station_id)
    JOIN env.cities c USING (city_id)
    WHERE c.in_model_cohort
      AND t.pm25 IS NOT NULL AND t.pm10 IS NOT NULL
      AND t.pm25 <= 1.1 * t.pm10                -- exclude physically inconsistent pairs
)
SELECT CASE WHEN GROUPING(city_name) = 0 THEN 'City' ELSE 'Region' END   AS level,
       COALESCE(city_name, region)                                       AS area,
       season,
       COUNT(*)                                                          AS hours,
       ROUND(AVG(pm25)::numeric, 1)                                      AS mean_pm25,
       ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY fine_ratio)::numeric, 2) AS median_pm25_pm10,
       ROUND(100.0 * AVG((fine_ratio >= 0.6)::int), 1)                   AS pct_hours_combustion_signature,
       ROUND(100.0 * AVG((fine_ratio <= 0.4)::int), 1)                   AS pct_hours_dust_signature,
       ROUND(AVG(no2_nox_ratio)::numeric, 2)                             AS mean_no2_nox
FROM hourly
GROUP BY GROUPING SETS ((region, season), (city_name, season))
ORDER BY level, area, season;
