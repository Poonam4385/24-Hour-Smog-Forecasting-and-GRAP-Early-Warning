"""Build and verify a NEW dedicated PostgreSQL warehouse; no existing DB is overwritten."""
import argparse, os, io, json, sys
from pathlib import Path
import pandas as pd
import psycopg
from aqews.config import POLLUTANTS
from aqews.features.pipeline import dense_hourly
from aqews.qc.sensor_qc import SensorQualityController
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--initialize-empty-db',action='store_true',required=True)
parser.add_argument('--data-root',type=Path,default=ROOT/'data')
args=parser.parse_args()
url=os.environ.get('AQ_DB_URL','').replace('postgresql+psycopg://','postgresql://')
if not url: raise SystemExit('Set AQ_DB_URL to a NEW empty PostgreSQL database.')
raw=args.data_root/'raw'; processed=args.data_root/'processed'
out=ROOT/'reports/evidence/postgresql'; out.mkdir(parents=True,exist_ok=True)
stations=pd.read_csv(raw/'stations.csv')
def copy_rows(conn,table,fields,df):
    with conn.cursor().copy(f"COPY {table} ({','.join(fields)}) FROM STDIN WITH (FORMAT CSV, NULL '')") as cp:
        cp.write(df.to_csv(index=False,header=False,na_rep='').encode())
def sql(conn,name):
    print('Executing',name,flush=True)
    # Split known script statements (none contain embedded semicolons in literals).
    for stmt in (ROOT/'sql'/name).read_text().split(';'):
        if not stmt.strip() or all(x.strip().startswith('--') or not x.strip() for x in stmt.splitlines()):continue
        cur=conn.execute(stmt)
        if cur.description:
            df=pd.DataFrame(cur.fetchmany(20),columns=[x.name for x in cur.description])
            df.to_csv(out/f'{name[:2]}_query_{cur.description[0].name}.csv',index=False)
def export(conn,name,query):
    cur=conn.execute(query)
    df=pd.DataFrame(cur.fetchall(),columns=[x.name for x in cur.description])
    df.to_csv(out/name,index=False)
    return df
db_pol=['pm25','pm10','no','no2','nox','nh3','co','so2','o3','benzene','toluene','xylene']
with psycopg.connect(url) as conn:
    if conn.execute("SELECT count(*) FROM information_schema.schemata WHERE schema_name IN ('staging','env','analytics','ref')").fetchone()[0]:
        raise SystemExit('Not an empty warehouse: use a new database.')
    conn.execute('SET work_mem = \'64MB\'')
    sql(conn,'01_schema.sql')
    copy_rows(conn,'staging.stations_raw',['station_id','station_name','city','state','status'],stations[['StationId','StationName','City','State','Status']])
    n=0
    for chunk in pd.read_csv(raw/'station_hour.csv',chunksize=200000):
        copy_rows(conn,'staging.station_hour_raw',['station_id','measured_at',*db_pol,'source_aqi','source_aqi_bucket'],chunk[['StationId','Datetime',*POLLUTANTS,'AQI','AQI_Bucket']]);n+=len(chunk)
        print('Raw rows loaded:',n,flush=True)
    days=pd.read_csv(raw/'station_day.csv')
    copy_rows(conn,'staging.station_day_raw',['station_id','summary_date','source_aqi','source_aqi_bucket'],days[['StationId','Date','AQI','AQI_Bucket']])
    city=pd.read_csv(raw/'city_day.csv')
    conn.execute('CREATE TABLE staging.city_day_raw (city text, summary_date date, pm25 real, pm10 real, no real, no2 real, nox real, nh3 real, co real, so2 real, o3 real, benzene real, toluene real, xylene real, source_aqi real, source_aqi_bucket text)')
    copy_rows(conn,'staging.city_day_raw',['city','summary_date',*db_pol,'source_aqi','source_aqi_bucket'],city[['City','Date',*POLLUTANTS,'AQI','AQI_Bucket']])
    conn.execute('CREATE INDEX ON staging.station_hour_raw(station_id)')
    load=(ROOT/'sql/02_load.sql').read_text()
    conn.execute(load.split('INSERT INTO env.hourly_pollutant_telemetry')[0])
    # Keep actual modelling cohort QC identical to quick_run (eligible peers only).
    eligibility=pd.read_csv(ROOT/'reports/evidence/station_eligibility.csv')
    eligible=set(eligibility.loc[eligibility.eligible,'StationId'])
    count_clean=0
    for city_name, group in stations.groupby('City'):
        for ids in [group.loc[group.StationId.isin(eligible),'StationId'].tolist(),group.loc[~group.StationId.isin(eligible),'StationId'].tolist()]:
            if not ids:continue
            cur=conn.execute('SELECT station_id, measured_at,'+','.join(db_pol)+' FROM staging.station_hour_raw WHERE station_id=ANY(%s) ORDER BY station_id,measured_at',(ids,))
            df=pd.DataFrame(cur.fetchall(),columns=['StationId','Datetime',*POLLUTANTS])
            if df.empty:continue
            df['City']=city_name
            if df.duplicated(['StationId','Datetime']).any():
                df=df.groupby(['StationId','Datetime','City'],as_index=False)[POLLUTANTS].mean()
            clean=SensorQualityController().fit_transform(dense_hourly(df))
            copy_rows(conn,'env.hourly_pollutant_telemetry',['station_id','measured_at',*db_pol,'qc_flags'],clean[['StationId','Datetime',*POLLUTANTS,'qc_flags']].sort_values(['Datetime','StationId']))
            count_clean+=len(clean)
        print('QC city:',city_name,flush=True)
    conn.execute('UPDATE env.cities SET in_model_cohort = city_name = ANY(%s)',(eligibility.loc[eligibility.eligible,'City'].unique().tolist(),))
    conn.execute('ANALYZE env.hourly_pollutant_telemetry')
    for name in ['03_q1_cpcb_aqi.sql','05_q2_sensor_health.sql','06_q3_surge_velocity.sql','07_q4_naaqs_breach.sql','08_q5_source_signature.sql']:
        sql(conn,name)
    fc=pd.read_parquet(processed/'forecasts.parquet')
    fc=fc[fc.period=='holdout'].copy()
    fc['model_version']='lgbm_v1'
    fc=fc.rename(columns={'StationId':'station_id','Datetime':'issued_at','horizon':'horizon_h','lightgbm':'pm25_pred','actual_pm':'pm25_actual','p_vp':'p_very_poor_plus','p_sev':'p_severe','alert':'alert_level','top_driver':'top_feature_1'})
    fields=['station_id','issued_at','horizon_h','model_version','pm25_pred','pm25_actual','p_very_poor_plus','p_severe','alert_level','top_feature_1']
    copy_rows(conn,'env.aqi_forecasts',fields,fc[fields])
    sql(conn,'09_q6_q7_episodes_forecasts.sql');sql(conn,'10_views.sql')
    for name in ['mv_city_daily','mv_sensor_health','mv_forecast_daily','mv_station_latest']:
        export(conn,name+'.csv',f'SELECT * FROM analytics.{name} LIMIT 20')
    rowcounts=[]
    for table,expected in [('staging.station_hour_raw',n),('staging.station_day_raw',len(days)),('staging.city_day_raw',len(city)),('staging.stations_raw',len(stations)),('env.hourly_pollutant_telemetry',count_clean),('env.aqi_forecasts',len(fc))]:
        observed=conn.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
        rowcounts.append(dict(table=table,expected=expected,observed=observed,match=expected==observed))
    pd.DataFrame(rowcounts).to_csv(out/'row_counts.csv',index=False)
    # deterministic random station-days from preserved Python processed data, including missing AQI
    clean=pd.concat([pd.read_parquet(p,columns=['StationId','Datetime','AQI_calc']) for p in sorted(processed.glob('clean_*.parquet'))],ignore_index=True)
    sample=clean[(clean.Datetime.dt.hour==23)&clean.AQI_calc.notna()].sample(n=100,random_state=42).copy()
    sample['date']=sample.Datetime.dt.date
    rows=[]
    for a in sample.itertuples(index=False):
        q=conn.execute('SELECT aqi,source_aqi FROM env.daily_aqi_summaries WHERE station_id=%s AND summary_date=%s',(a.StationId,a.date)).fetchone()
        rows.append(dict(station=a.StationId,date=a.date,python_aqi=a.AQI_calc,sql_aqi=q[0] if q else None,source_aqi=q[1] if q else None,match=bool(q and q[0]==a.AQI_calc)))
    p=pd.DataFrame(rows);p.to_csv(out/'aqi_parity_100.csv',index=False)
    print('Python-SQL match:',p.match.sum(),'/100',flush=True)
    export(conn,'index_sizes.csv',"SELECT indexname,pg_size_pretty(pg_relation_size(('env.'||indexname)::regclass)) AS size FROM pg_indexes WHERE schemaname='env' AND tablename='hourly_pollutant_telemetry'")
    for label,q in [('btree',"SELECT * FROM env.hourly_pollutant_telemetry WHERE station_id='DL002' AND measured_at BETWEEN '2019-11-01' AND '2019-11-03'"),('time_range',"SELECT count(*) FROM env.hourly_pollutant_telemetry WHERE measured_at BETWEEN '2019-11-01' AND '2019-11-03'")]:
        lines=conn.execute('EXPLAIN (ANALYZE, BUFFERS) '+q).fetchall();(out/f'explain_{label}.txt').write_text('\n'.join(x[0] for x in lines))
    status={'row_counts_match':all(r['match'] for r in rowcounts),'python_sql_aqi_matches':int(p.match.sum()),'python_sql_aqi_sample':len(p),'status':'executed; review evidence and differences'}
    (out/'status.json').write_text(json.dumps(status,indent=2))
    conn.commit()
    print('Warehouse committed; evidence:',out,flush=True)
