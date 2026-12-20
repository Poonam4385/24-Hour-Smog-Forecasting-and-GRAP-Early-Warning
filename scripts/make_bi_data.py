"""Create Power BI import tables from measured project CSV exports."""
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];D=ROOT/'dashboard'
c=pd.read_csv(D/'city_observed.csv');f=pd.read_csv(D/'station_forecasts.csv')
t=pd.read_csv(ROOT/'reports/metrics/thresholds.csv')
th=float(t[(t.horizon==24)&(t.hazard=='sev')].threshold.iloc[0])
geo={'Delhi':(28.61,77.21),'Gurugram':(28.46,77.03),'Lucknow':(26.85,80.95),'Patna':(25.61,85.14),'Jaipur':(26.91,75.79),'Chennai':(13.08,80.27),'Bengaluru':(12.97,77.59)}
g=pd.DataFrame([(n,*xy) for n,xy in geo.items()],columns=['City','Latitude','Longitude'])
f=f[f.horizon==24].copy();f['ReportDate']=(pd.to_datetime(f.date)-pd.Timedelta(days=1)).dt.strftime('%Y-%m-%d')
f['SevereHotspot']=f.p_sev.ge(th).astype(int)
s=f.groupby(['City','ReportDate'],as_index=False).agg(PredictedPM25=('pm_pred','mean'),PredictedAQIProxy=('pred_aqi','mean'),SevereHotspots=('SevereHotspot','sum'),ForecastStations=('StationId','nunique'))
c=c.rename(columns={'date':'ReportDate','aqi':'ObservedAQI','reporting':'ReportingStations','breaches':'NAAQSBreaches','prominent_pollutant':'DominantPollutant','uptime':'SensorUptime'})
c=c.merge(s,on=['City','ReportDate'],how='left').merge(g,on='City',how='left')
c['CityDateKey']=c.City+'|'+c.ReportDate;f['CityDateKey']=f.City+'|'+f.ReportDate
c.to_csv(D/'PowerBI_City_Daily.csv',index=False);f.to_csv(D/'PowerBI_Station_Forecast.csv',index=False)
print('Power BI import tables:',len(c),'city-days;',len(f),'station-day forecasts. Default threshold:',th)
