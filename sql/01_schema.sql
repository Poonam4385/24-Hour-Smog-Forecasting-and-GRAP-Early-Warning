CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS ref;
CREATE SCHEMA IF NOT EXISTS env;
CREATE SCHEMA IF NOT EXISTS analytics;
 
-- ---------- Staging: raw hourly rows exactly as loaded ----------
CREATE TABLE staging.station_hour_raw (
    station_id TEXT NOT NULL, measured_at TIMESTAMP NOT NULL,         -- IST
    pm25 REAL, pm10 REAL, no REAL, no2 REAL, nox REAL, nh3 REAL, co REAL, so2 REAL,
    o3 REAL, benzene REAL, toluene REAL, xylene REAL,
    source_aqi REAL, source_aqi_bucket TEXT, qc_flags SMALLINT NOT NULL DEFAULT 0
);
CREATE TABLE staging.stations_raw (
    station_id TEXT PRIMARY KEY, station_name TEXT, city TEXT, state TEXT, status TEXT
);
CREATE TABLE staging.station_day_raw (            -- only what is needed for reconciliation
    station_id TEXT NOT NULL, summary_date DATE NOT NULL,
    source_aqi REAL, source_aqi_bucket TEXT,
    PRIMARY KEY (station_id, summary_date)
);
 
-- ---------- Reference tables ----------
CREATE TABLE ref.aqi_breakpoints (
    pollutant TEXT NOT NULL, band SMALLINT NOT NULL CHECK (band BETWEEN 1 AND 6),
    category  TEXT NOT NULL,
    conc_lo NUMERIC NOT NULL, conc_hi NUMERIC NOT NULL,
    aqi_lo  SMALLINT NOT NULL, aqi_hi SMALLINT NOT NULL,
    PRIMARY KEY (pollutant, band)
);
CREATE TABLE ref.naaqs_limits (
    pollutant TEXT PRIMARY KEY, averaging TEXT NOT NULL, limit_value NUMERIC NOT NULL, unit TEXT NOT NULL
);
CREATE TABLE ref.grap_stages (
    stage TEXT PRIMARY KEY, aqi_from SMALLINT NOT NULL, aqi_to SMALLINT NOT NULL, actions TEXT NOT NULL
);
 
-- ---------- Core environmental schema ----------
CREATE TABLE env.cities (
    city_id          SMALLSERIAL PRIMARY KEY,
    city_name        TEXT NOT NULL UNIQUE,
    state            TEXT NOT NULL,
    region           TEXT NOT NULL CHECK (region IN ('North-IGP', 'North-West', 'West',
                                                     'East', 'South', 'North-East', 'Central')),
    latitude         NUMERIC(8,5),
    longitude        NUMERIC(8,5),
    in_model_cohort  BOOLEAN NOT NULL DEFAULT FALSE
);
 
CREATE TABLE env.monitoring_stations (
    station_id     TEXT PRIMARY KEY,
    station_name   TEXT NOT NULL,
    city_id        SMALLINT NOT NULL REFERENCES env.cities (city_id),
    status         TEXT,
    first_reading  TIMESTAMP,
    last_reading   TIMESTAMP
);
 
CREATE TABLE env.hourly_pollutant_telemetry (
    station_id   TEXT NOT NULL REFERENCES env.monitoring_stations (station_id),
    measured_at  TIMESTAMP NOT NULL,                               -- IST, hour start
    pm25 REAL CHECK (pm25 >= 0), pm10 REAL CHECK (pm10 >= 0),
    no REAL, no2 REAL, nox REAL, nh3 REAL, co REAL, so2 REAL, o3 REAL,
    benzene REAL, toluene REAL, xylene REAL,
    qc_flags     SMALLINT NOT NULL DEFAULT 0,   -- bitmask, see Section 10.2
    PRIMARY KEY (station_id, measured_at)       -- composite B-Tree
);
-- BRIN: tiny index, ideal for time-range scans when rows are loaded in time order
CREATE INDEX brin_telemetry_time ON env.hourly_pollutant_telemetry
    USING BRIN (measured_at) WITH (pages_per_range = 32);
 
CREATE TABLE env.daily_aqi_summaries (
    station_id   TEXT NOT NULL REFERENCES env.monitoring_stations (station_id),
    summary_date DATE NOT NULL,
    pm25_24h REAL, pm10_24h REAL, no2_24h REAL, so2_24h REAL, nh3_24h REAL,
    co_8h_max REAL, o3_8h_max REAL,
    si_pm25 SMALLINT, si_pm10 SMALLINT, si_no2 SMALLINT, si_so2 SMALLINT,
    si_nh3 SMALLINT, si_co SMALLINT, si_o3 SMALLINT,
    aqi SMALLINT CHECK (aqi BETWEEN 0 AND 500),
    aqi_category TEXT,
    prominent_pollutant TEXT,
    n_subindices SMALLINT,
    source_aqi REAL,                              -- for reconciliation only
    PRIMARY KEY (station_id, summary_date)
);
CREATE INDEX idx_daily_date ON env.daily_aqi_summaries (summary_date, aqi DESC);
 
CREATE TABLE env.aqi_forecasts (
    station_id        TEXT NOT NULL REFERENCES env.monitoring_stations (station_id),
    issued_at         TIMESTAMP NOT NULL,
    horizon_h         SMALLINT NOT NULL CHECK (horizon_h IN (6, 12, 24)),
    target_time       TIMESTAMP GENERATED ALWAYS AS (issued_at + horizon_h * INTERVAL '1 hour') STORED,
    model_version     TEXT NOT NULL,
    pm25_pred         REAL NOT NULL CHECK (pm25_pred >= 0),
    pm25_actual       REAL,                       -- filled after the target hour (evaluation)
    p_very_poor_plus  REAL CHECK (p_very_poor_plus BETWEEN 0 AND 1),
    p_severe          REAL CHECK (p_severe BETWEEN 0 AND 1),
    alert_level       TEXT CHECK (alert_level IN ('None', 'Very Poor+', 'Severe')),
    driver_family_1 TEXT, driver_family_1_pct REAL,
    driver_family_2 TEXT, driver_family_2_pct REAL,
    top_feature_1 TEXT, top_feature_2 TEXT, top_feature_3 TEXT,
    PRIMARY KEY (station_id, issued_at, horizon_h, model_version)
);
CREATE INDEX idx_fc_target ON env.aqi_forecasts (target_time, horizon_h, model_version);
