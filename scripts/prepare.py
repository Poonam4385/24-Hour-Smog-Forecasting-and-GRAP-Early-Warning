from pathlib import Path
import json, logging
import pandas as pd
from aqews.config import POLLUTANTS, COHORT
from aqews.io.loader import ChunkedTelemetryLoader
from aqews.features.pipeline import dense_hourly,build_features
logging.basicConfig(level=logging.INFO)
raw=Path('data/raw'); out=Path('data/processed'); out.mkdir(parents=True,exist_ok=True)
required=['stations.csv','station_hour.csv','station_day.csv','city_day.csv']
missing=[f for f in required if not (raw/f).exists()]
if missing: raise SystemExit(f'Missing CPCB source files: {missing}. See README.')
# Full dataset stays partitioned; separate cohort processing.
inter=Path('data/interim/telemetry')
if inter.exists(): raise SystemExit('Remove old data/interim/telemetry before rerunning, to prevent duplicated partitions.')
stats=ChunkedTelemetryLoader(raw,inter).run()
stations=pd.read_csv(raw/'stations.csv')
chunks=[]
for chunk in pd.read_csv(raw/'station_hour.csv',chunksize=300000,parse_dates=['Datetime'],dtype={p:'float32' for p in POLLUTANTS}):
    chunk=chunk.merge(stations[['StationId','City']],on='StationId',validate='many_to_one')
    chunks.append(chunk[chunk.City.isin(COHORT)].drop(columns=['AQI','AQI_Bucket'],errors='ignore'))
df=pd.concat(chunks,ignore_index=True)
del chunks
train=df[df.Datetime<pd.Timestamp('2019-09-29')]
cov=train.groupby(['StationId','City']).agg(first=('Datetime','min'),last=('Datetime','max'),valid=('PM2.5','count')).reset_index()
cov['hours']=(cov['last']-cov['first']).dt.total_seconds()/3600+1
cov['uptime']=cov.valid/cov.hours
cov['eligible']=(cov.hours>=2*365*24)&(cov.uptime>=.7)
cov.to_csv('reports/evidence/station_eligibility.csv',index=False)
eligible=cov[cov.eligible]
missing_cities=sorted(set(COHORT)-set(eligible.City))
if missing_cities: print('WARNING: missing eligible cities, review regional replacements:',missing_cities)
df=df[df.StationId.isin(eligible.StationId)]
if df.empty: raise SystemExit('No eligible stations')
features,aq=build_features(dense_hourly(df))
aq.to_parquet(out/'clean.parquet',index=False)
features.to_parquet(out/'features.parquet',index=False)
stats.update({'eligible_stations':len(eligible),'excluded_cities':missing_cities,'feature_rows':len(features)})
Path('reports/evidence/ingestion.json').write_text(json.dumps(stats,indent=2))
print(stats)
