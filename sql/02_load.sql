-- CPCB breakpoints (concentration -> index). Bands are continuous: lo inclusive, hi exclusive,
-- band 6 (Severe) is open-ended and capped at 500 (see Section 5.4).
INSERT INTO ref.aqi_breakpoints VALUES
('PM2.5',1,'Good',0,30,0,50),('PM2.5',2,'Satisfactory',30,60,50,100),('PM2.5',3,'Moderate',60,90,100,200),
('PM2.5',4,'Poor',90,120,200,300),('PM2.5',5,'Very Poor',120,250,300,400),('PM2.5',6,'Severe',250,380,400,500),
('PM10',1,'Good',0,50,0,50),('PM10',2,'Satisfactory',50,100,50,100),('PM10',3,'Moderate',100,250,100,200),
('PM10',4,'Poor',250,350,200,300),('PM10',5,'Very Poor',350,430,300,400),('PM10',6,'Severe',430,510,400,500),
('NO2',1,'Good',0,40,0,50),('NO2',2,'Satisfactory',40,80,50,100),('NO2',3,'Moderate',80,180,100,200),
('NO2',4,'Poor',180,280,200,300),('NO2',5,'Very Poor',280,400,300,400),('NO2',6,'Severe',400,520,400,500),
('SO2',1,'Good',0,40,0,50),('SO2',2,'Satisfactory',40,80,50,100),('SO2',3,'Moderate',80,380,100,200),
('SO2',4,'Poor',380,800,200,300),('SO2',5,'Very Poor',800,1600,300,400),('SO2',6,'Severe',1600,2400,400,500),
('NH3',1,'Good',0,200,0,50),('NH3',2,'Satisfactory',200,400,50,100),('NH3',3,'Moderate',400,800,100,200),
('NH3',4,'Poor',800,1200,200,300),('NH3',5,'Very Poor',1200,1800,300,400),('NH3',6,'Severe',1800,2200,400,500),
('CO',1,'Good',0,1,0,50),('CO',2,'Satisfactory',1,2,50,100),('CO',3,'Moderate',2,10,100,200),
('CO',4,'Poor',10,17,200,300),('CO',5,'Very Poor',17,34,300,400),('CO',6,'Severe',34,51,400,500),
('O3',1,'Good',0,50,0,50),('O3',2,'Satisfactory',50,100,50,100),('O3',3,'Moderate',100,168,100,200),
('O3',4,'Poor',168,208,200,300),('O3',5,'Very Poor',208,748,300,400),('O3',6,'Severe',748,1028,400,500);
 
INSERT INTO ref.naaqs_limits VALUES
('PM2.5','24h',60,'ug/m3'),('PM10','24h',100,'ug/m3'),('NO2','24h',80,'ug/m3'),
('SO2','24h',80,'ug/m3'),('NH3','24h',400,'ug/m3'),('O3','8h',100,'ug/m3'),('CO','8h',2,'mg/m3');
 
INSERT INTO ref.grap_stages VALUES
('Stage I',201,300,'Dust control, no open burning, vehicle PUC enforcement'),
('Stage II',301,400,'Diesel generator restrictions, more public transport, road cleaning'),
('Stage III',401,450,'Halt non-essential construction/demolition, older vehicle restrictions'),
('Stage IV',451,500,'Heavy-vehicle entry restrictions, closures, work-from-home advisories');
 
-- Cities and stations from staging/stations.csv (loaded by Python into staging.stations_raw)
INSERT INTO env.cities (city_name, state, region, in_model_cohort)
SELECT DISTINCT city, state,
       CASE WHEN city IN ('Delhi','Gurugram','Lucknow','Patna','Amritsar','Chandigarh') THEN 'North-IGP'
            WHEN city IN ('Jaipur') THEN 'North-West'
            WHEN city IN ('Ahmedabad','Mumbai') THEN 'West'
            WHEN city IN ('Kolkata','Brajrajnagar','Talcher','Jorapokhar') THEN 'East'
            WHEN city IN ('Guwahati','Shillong','Aizawl') THEN 'North-East'
            WHEN city IN ('Bhopal') THEN 'Central'
            ELSE 'South' END,
       city IN ('Delhi','Gurugram','Lucknow','Patna','Jaipur','Ahmedabad','Mumbai',
                'Kolkata','Chennai','Bengaluru')
FROM staging.stations_raw;
-- Latitude/longitude: UPDATE env.cities from your documented city coordinate lookup CSV.
 
INSERT INTO env.monitoring_stations (station_id, station_name, city_id, status, first_reading, last_reading)
SELECT s.station_id, s.station_name, c.city_id, s.status, MIN(r.measured_at), MAX(r.measured_at)
FROM staging.stations_raw s
JOIN env.cities c ON c.city_name = s.city
LEFT JOIN staging.station_hour_raw r ON r.station_id = s.station_id
GROUP BY s.station_id, s.station_name, c.city_id, s.status;
 
INSERT INTO env.hourly_pollutant_telemetry
SELECT station_id, measured_at, pm25, pm10, no, no2, nox, nh3, co, so2, o3,
       benzene, toluene, xylene, qc_flags
FROM staging.station_hour_raw
ORDER BY measured_at, station_id;          -- physical time order makes BRIN effective
ANALYZE env.hourly_pollutant_telemetry;
