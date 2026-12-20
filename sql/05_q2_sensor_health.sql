-- Dense station-hour grid between each station's first and last reading
CREATE OR REPLACE VIEW analytics.v_station_hour_grid AS
SELECT s.station_id, g.hour_ts,
       (t.pm25 IS NOT NULL)                         AS pm25_ok,
       COALESCE((t.qc_flags & 4) <> 0, FALSE)       AS flatline,
       COALESCE(t.qc_flags <> 0, FALSE)             AS any_qc_flag
FROM env.monitoring_stations s
CROSS JOIN LATERAL generate_series(s.first_reading, s.last_reading, INTERVAL '1 hour') AS g (hour_ts)
LEFT JOIN env.hourly_pollutant_telemetry t
       ON t.station_id = s.station_id AND t.measured_at = g.hour_ts;
 
-- (a) Monthly uptime per station  -> materialized for BI
CREATE MATERIALIZED VIEW analytics.mv_sensor_health AS
SELECT g.station_id, s.station_name, c.city_name,
       DATE_TRUNC('month', g.hour_ts)::date                AS month,
       COUNT(*)                                            AS expected_hours,
       SUM(g.pm25_ok::int)                                 AS reported_hours,
       ROUND(100.0 * AVG(g.pm25_ok::int), 1)               AS pm25_uptime_pct,
       SUM(g.flatline::int)                                AS flatline_hours,
       ROUND(100.0 * AVG(g.any_qc_flag::int), 2)           AS qc_flag_rate_pct
FROM analytics.v_station_hour_grid g
JOIN env.monitoring_stations s USING (station_id)
JOIN env.cities c USING (city_id)
GROUP BY g.station_id, s.station_name, c.city_name, DATE_TRUNC('month', g.hour_ts);
CREATE UNIQUE INDEX ON analytics.mv_sensor_health (station_id, month);
 
-- (b) Outage episodes with gaps-and-islands
WITH islands AS (
    SELECT station_id, hour_ts, pm25_ok,
           ROW_NUMBER() OVER (PARTITION BY station_id ORDER BY hour_ts)
         - ROW_NUMBER() OVER (PARTITION BY station_id, pm25_ok ORDER BY hour_ts) AS grp
    FROM analytics.v_station_hour_grid
)
SELECT station_id,
       MIN(hour_ts)                     AS outage_start,
       MAX(hour_ts)                     AS outage_end,
       COUNT(*)                         AS outage_hours,
       CASE WHEN COUNT(*) <= 3  THEN 'Short gap (forward-fill allowed)'
            WHEN COUNT(*) <= 24 THEN 'Medium dropout (flag, no fill)'
            ELSE 'Prolonged outage (exclude window)' END AS outage_class
FROM islands
WHERE NOT pm25_ok
GROUP BY station_id, grp
ORDER BY outage_hours DESC;
