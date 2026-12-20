CREATE MATERIALIZED VIEW analytics.mv_city_daily AS
WITH station_day AS (
    SELECT d.*, s.city_id,
           (d.pm25_24h  > 60)  AS pm25_breach,
           (d.pm10_24h  > 100) AS pm10_breach,
           (d.no2_24h   > 80)  AS no2_breach,
           (d.so2_24h   > 80)  AS so2_breach,
           (d.o3_8h_max > 100) AS o3_breach,
           (d.co_8h_max > 2)   AS co_breach
    FROM env.daily_aqi_summaries d
    JOIN env.monitoring_stations s USING (station_id)
)
SELECT c.city_id, c.city_name, c.state, c.region, c.latitude, c.longitude,
       sd.summary_date,
       COUNT(*)                                                   AS stations_reporting,
       ROUND(AVG(sd.aqi))                                         AS city_aqi,   -- mean of station AQIs
       MAX(sd.aqi)                                                AS worst_station_aqi,
       COUNT(*) FILTER (WHERE COALESCE(sd.pm25_breach OR sd.pm10_breach OR sd.no2_breach
                                       OR sd.so2_breach OR sd.o3_breach OR sd.co_breach, FALSE))
                                                                  AS stations_breaching_naaqs,
       COUNT(*) FILTER (WHERE sd.pm25_breach)                     AS stations_pm25_breach,
       COUNT(*) FILTER (WHERE sd.aqi >= 401)                      AS stations_severe,
       MODE() WITHIN GROUP (ORDER BY sd.prominent_pollutant)      AS dominant_pollutant
FROM station_day sd
JOIN env.cities c USING (city_id)
GROUP BY c.city_id, c.city_name, c.state, c.region, c.latitude, c.longitude, sd.summary_date;
CREATE UNIQUE INDEX ON analytics.mv_city_daily (city_id, summary_date);
