CREATE MATERIALIZED VIEW analytics.mv_hourly_aqi AS
WITH roll AS (
    SELECT station_id, measured_at,
           AVG(pm25) OVER w24 AS pm25_24h, COUNT(pm25) OVER w24 AS n_pm25,
           AVG(pm10) OVER w24 AS pm10_24h, COUNT(pm10) OVER w24 AS n_pm10,
           AVG(no2)  OVER w24 AS no2_24h,  COUNT(no2)  OVER w24 AS n_no2,
           AVG(so2)  OVER w24 AS so2_24h,  COUNT(so2)  OVER w24 AS n_so2,
           AVG(nh3)  OVER w24 AS nh3_24h,  COUNT(nh3)  OVER w24 AS n_nh3,
           AVG(co)   OVER w8  AS co_8h,    COUNT(co)   OVER w8  AS n_co,
           AVG(o3)   OVER w8  AS o3_8h,    COUNT(o3)   OVER w8  AS n_o3
    FROM env.hourly_pollutant_telemetry
    WINDOW w24 AS (PARTITION BY station_id ORDER BY measured_at
                   RANGE BETWEEN INTERVAL '23 hours' PRECEDING AND CURRENT ROW),
           w8  AS (PARTITION BY station_id ORDER BY measured_at
                   RANGE BETWEEN INTERVAL '7 hours' PRECEDING AND CURRENT ROW)
),
sufficient AS (                                   -- CPCB data-sufficiency rules
    SELECT station_id, measured_at,
           CASE WHEN n_pm25 >= 16 THEN pm25_24h END AS pm25_24h,
           CASE WHEN n_pm10 >= 16 THEN pm10_24h END AS pm10_24h,
           CASE WHEN n_no2  >= 16 THEN no2_24h  END AS no2_24h,
           CASE WHEN n_so2  >= 16 THEN so2_24h  END AS so2_24h,
           CASE WHEN n_nh3  >= 16 THEN nh3_24h  END AS nh3_24h,
           CASE WHEN n_co   >= 6  THEN co_8h    END AS co_8h,
           CASE WHEN n_o3   >= 6  THEN o3_8h    END AS o3_8h
    FROM roll
),
conc AS (                                         -- max 8 h average within trailing 24 h
    SELECT s.*,
           MAX(co_8h) OVER w24 AS co_8h_max,
           MAX(o3_8h) OVER w24 AS o3_8h_max
    FROM sufficient s
    WINDOW w24 AS (PARTITION BY station_id ORDER BY measured_at
                   RANGE BETWEEN INTERVAL '23 hours' PRECEDING AND CURRENT ROW)
),
long AS (
    SELECT c.station_id, c.measured_at, x.pollutant, x.value
    FROM conc c
    CROSS JOIN LATERAL (VALUES ('PM2.5', c.pm25_24h), ('PM10', c.pm10_24h), ('NO2', c.no2_24h),
                               ('SO2', c.so2_24h), ('NH3', c.nh3_24h),
                               ('CO', c.co_8h_max), ('O3', c.o3_8h_max)) AS x (pollutant, value)
    WHERE x.value IS NOT NULL
),
sub_index AS (                                    -- linear interpolation inside the band
    SELECT l.station_id, l.measured_at, l.pollutant,
           LEAST(500, b.aqi_lo + (LEAST(l.value, b.conc_hi) - b.conc_lo)
                               * (b.aqi_hi - b.aqi_lo) / (b.conc_hi - b.conc_lo)) AS si
    FROM long l
    JOIN ref.aqi_breakpoints b
      ON b.pollutant = l.pollutant
     AND l.value >= b.conc_lo
     AND (l.value < b.conc_hi OR b.band = 6)
),
aqi AS (
    SELECT station_id, measured_at,
           MAX(si)                                          AS aqi_raw,
           (ARRAY_AGG(pollutant ORDER BY si DESC))[1]       AS prominent_pollutant,
           COUNT(*)                                         AS n_subindices,
           BOOL_OR(pollutant IN ('PM2.5', 'PM10'))          AS has_pm,
           MAX(si) FILTER (WHERE pollutant = 'PM2.5')       AS si_pm25,
           MAX(si) FILTER (WHERE pollutant = 'PM10')        AS si_pm10,
           MAX(si) FILTER (WHERE pollutant = 'NO2')         AS si_no2,
           MAX(si) FILTER (WHERE pollutant = 'SO2')         AS si_so2,
           MAX(si) FILTER (WHERE pollutant = 'NH3')         AS si_nh3,
           MAX(si) FILTER (WHERE pollutant = 'CO')          AS si_co,
           MAX(si) FILTER (WHERE pollutant = 'O3')          AS si_o3
    FROM sub_index
    GROUP BY station_id, measured_at
)
SELECT c.station_id, c.measured_at,
       c.pm25_24h, c.pm10_24h, c.no2_24h, c.so2_24h, c.nh3_24h, c.co_8h_max, c.o3_8h_max,
       ROUND(a.si_pm25) AS si_pm25, ROUND(a.si_pm10) AS si_pm10, ROUND(a.si_no2) AS si_no2,
       ROUND(a.si_so2)  AS si_so2,  ROUND(a.si_nh3)  AS si_nh3,  ROUND(a.si_co)  AS si_co,
       ROUND(a.si_o3)   AS si_o3,
       a.n_subindices,
       CASE WHEN a.n_subindices >= 3 AND a.has_pm THEN ROUND(a.aqi_raw)::smallint END AS aqi,
       CASE WHEN a.n_subindices >= 3 AND a.has_pm THEN a.prominent_pollutant END       AS prominent_pollutant
FROM conc c
LEFT JOIN aqi a USING (station_id, measured_at);
 
CREATE UNIQUE INDEX ON analytics.mv_hourly_aqi (station_id, measured_at);
 
-- Daily AQI = the rolling value at 23:00, whose 24 h window is exactly 00:00-23:00 of that day
INSERT INTO env.daily_aqi_summaries
SELECT h.station_id, h.measured_at::date,
       h.pm25_24h, h.pm10_24h, h.no2_24h, h.so2_24h, h.nh3_24h, h.co_8h_max, h.o3_8h_max,
       h.si_pm25, h.si_pm10, h.si_no2, h.si_so2, h.si_nh3, h.si_co, h.si_o3,
       h.aqi,
       CASE WHEN h.aqi IS NULL THEN NULL WHEN h.aqi <= 50 THEN 'Good'
            WHEN h.aqi <= 100 THEN 'Satisfactory' WHEN h.aqi <= 200 THEN 'Moderate'
            WHEN h.aqi <= 300 THEN 'Poor' WHEN h.aqi <= 400 THEN 'Very Poor' ELSE 'Severe' END,
       h.prominent_pollutant, h.n_subindices, d.source_aqi
FROM analytics.mv_hourly_aqi h
LEFT JOIN staging.station_day_raw d
       ON d.station_id = h.station_id AND d.summary_date = h.measured_at::date
WHERE EXTRACT(HOUR FROM h.measured_at) = 23;
