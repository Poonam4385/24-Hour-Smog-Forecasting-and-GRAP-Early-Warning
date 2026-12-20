"""Dense hourly clock, causal transformations and exact-time labels."""
import numpy as np
import pandas as pd
from aqews.config import POLLUTANTS, COHORT
from aqews.qc.sensor_qc import SensorQualityController
from aqews.aqi.cpcb import CPCBSubIndexTransformer
from aqews.features.transformers import CyclicalTimeEncoder, LagRollingFeatureBuilder, SourceRatioTransformer

REGIONS = dict(zip(COHORT, ['North-IGP']*4+['North-West','West','West','East','South','South']))
def season(t):
    return t.dt.month.map({12:'Winter',1:'Winter',2:'Winter',3:'Pre-monsoon',4:'Pre-monsoon',5:'Pre-monsoon',6:'Monsoon',7:'Monsoon',8:'Monsoon',9:'Monsoon',10:'Post-monsoon',11:'Post-monsoon'})
def dense_hourly(frame):
    if frame.duplicated(['StationId','Datetime']).any():
        raise ValueError('Duplicate station/hour keys: inspect before continuing.')
    blocks=[]
    for key,g in frame.groupby('StationId',sort=True):
        g=g.set_index('Datetime').sort_index()
        if not (g.index == g.index.floor('h')).all(): raise ValueError('Non-hourly timestamp')
        g=g.reindex(pd.date_range(g.index.min(),g.index.max(),freq='h',name='Datetime'))
        g['StationId']=key
        g['City']=g.City.dropna().iloc[0]
        blocks.append(g.reset_index())
    return pd.concat(blocks,ignore_index=True)
def build_features(dense):
    clean=SensorQualityController().fit_transform(dense)
    aq=CPCBSubIndexTransformer().fit_transform(clean)
    f=aq.copy()
    g=f.groupby('StationId',sort=False)
    valid=f['PM2.5'].notna()
    last=f.Datetime.where(valid).groupby(f.StationId).ffill()
    f['hours_since_valid']=(f.Datetime-last).dt.total_seconds()/3600
    f['valid_frac_24h']=valid.astype(float).groupby(f.StationId).transform(lambda x:x.rolling(24,min_periods=1).mean())
    f['qc_count_24h']=f.qc_flags.ne(0).astype(int).groupby(f.StationId).transform(lambda x:x.rolling(24,min_periods=1).sum())
    f[POLLUTANTS]=g[POLLUTANTS].ffill(limit=3)
    # Targets always come from unfilled, QC-screened observations.
    y=aq[['StationId','Datetime','PM2.5','AQI_calc','qc_flags']].copy()
    y.loc[y.qc_flags.astype(int).map(lambda v: bool(v&32)),'PM2.5']=np.nan
    f=CyclicalTimeEncoder().fit_transform(f)
    f=SourceRatioTransformer().fit_transform(f)
    keys=[f.City,f.Datetime]
    grp=f.groupby(keys)['PM2.5']
    n=grp.transform('count')-f['PM2.5'].notna().astype(int)
    f['city_peer_mean']=(grp.transform('sum')-f['PM2.5'].fillna(0))/n.replace(0,np.nan)
    f['city_anomaly']=f['PM2.5']-f['city_peer_mean']
    f['city_peer_mean_lag24']=f.groupby('StationId')['city_peer_mean'].shift(24)
    for c in ['ratio_pm25_pm10','ratio_no2_nox']:
        f[c+'_mean24']=f.groupby('StationId')[c].transform(lambda s:s.rolling(24,min_periods=12).mean())
    f=LagRollingFeatureBuilder(['PM2.5','PM10','NO2','CO','SO2','O3']).fit_transform(f)
    f['season']=season(f.Datetime)
    f['region']=f.City.map(REGIONS)
    for h in (6,12,24):
        target=y.groupby('StationId')['PM2.5'].shift(-h)
        true_aqi=y.groupby('StationId')['AQI_calc'].shift(-h)
        f[f'y_pm_{h}']=target
        f[f'y_vp_{h}']=true_aqi.ge(301).where(true_aqi.notna()).astype(float)
        f[f'y_sev_{h}']=true_aqi.ge(401).where(true_aqi.notna()).astype(float)
        f[f'naive_{h}']=y.groupby('StationId')['PM2.5'].shift(24-h)
    return f, aq
