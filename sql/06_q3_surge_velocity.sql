WITH base AS (
    SELECT t.station_id, s.city_id, t.measured_at, t.pm25,
           FIRST_VALUE(t.pm25) OVER (PARTITION BY t.station_id ORDER BY t.measured_at
                RANGE BETWEEN INTERVAL '1 hour' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pm25_1h_ago,
           FIRST_VALUE(t.pm25) OVER (PARTITION BY t.station_id ORDER BY t.measured_at
                RANGE BETWEEN INTERVAL '3 hours' PRECEDING AND INTERVAL '3 hours' PRECEDING) AS pm25_3h_ago,
           FIRST_VALUE(t.pm25) OVER (PARTITION BY t.station_id ORDER BY t.measured_at
                RANGE BETWEEN INTERVAL '6 hours' PRECEDING AND INTERVAL '6 hours' PRECEDING) AS pm25_6h_ago
    FROM env.hourly_pollutant_telemetry t
    JOIN env.monitoring_stations s USING (station_id)
),
velocity AS (
    SELECT b.*,
           (pm25 - pm25_3h_ago) / 3.0                                   AS surge_ug_per_h_3h,
           (pm25 - pm25_6h_ago) / 6.0                                   AS surge_ug_per_h_6h,
           (pm25 - pm25_3h_ago) / 3.0 >= 30 AND pm25 >= 90              AS is_rapid_surge
    FROM base b
),
city_sync AS (
    SELECT v.*,
           SUM(is_rapid_surge::int) OVER (PARTITION BY city_id, measured_at) AS stations_surging_in_city,
           COUNT(pm25)              OVER (PARTITION BY city_id, measured_at) AS stations_reporting_in_city
    FROM velocity v
)
SELECT c.city_name, cs.station_id, cs.measured_at, cs.pm25, cs.pm25_3h_ago,
       ROUND(cs.surge_ug_per_h_3h::numeric, 1)                          AS surge_ug_per_h_3h,
       ROUND(cs.surge_ug_per_h_6h::numeric, 1)                          AS surge_ug_per_h_6h,
       cs.stations_surging_in_city, cs.stations_reporting_in_city,
       CASE WHEN cs.stations_surging_in_city >= GREATEST(2, 0.5 * cs.stations_reporting_in_city)
            THEN 'Regional / city-wide surge' ELSE 'Local surge' END    AS surge_scope,
       RANK() OVER (PARTITION BY cs.city_id ORDER BY cs.surge_ug_per_h_3h DESC) AS city_rank
FROM city_sync cs
JOIN env.cities c USING (city_id)
WHERE cs.is_rapid_surge
ORDER BY cs.surge_ug_per_h_3h DESC
LIMIT 500;
