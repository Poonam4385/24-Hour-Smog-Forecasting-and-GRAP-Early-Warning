# Expected source schema (from PRD; verify headers after download)
- stations.csv: StationId (key), StationName, City, State, Status.
- station_hour.csv: StationId, Datetime (IST; hour start); PM2.5, PM10, NO, NO2, NOx, NH3, CO, SO2, O3, Benzene, Toluene, Xylene, AQI, AQI_Bucket. Pollutants µg/m³ except CO mg/m³. Source AQI for audit only.
- station_day.csv: StationId, Date, pollutant columns, AQI, AQI_Bucket; daily.
- city_day.csv: City, Date, pollutant columns, AQI, AQI_Bucket; daily.
- feature store: current causal measurements, lags and rolls; y_pm_h (future PM2.5), y_vp_h (future calculated AQI >=301), y_sev_h (>=401); missing labels remain null, not negative.
