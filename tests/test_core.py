import numpy as np
import pandas as pd
from aqews.config import POLLUTANTS
from aqews.aqi.cpcb import cpcb_sub_index,CPCBSubIndexTransformer
from aqews.features.pipeline import dense_hourly,build_features
from aqews.models.split import TemporalPanelSplitter

def fixture():
    rng=np.random.default_rng(42)
    ts=pd.date_range('2019-01-01',periods=100,freq='h')
    d=pd.DataFrame({'StationId':'TEST','City':'Delhi','Datetime':ts})
    for p in POLLUTANTS: d[p]=rng.uniform(10,20,len(d))
    d['PM2.5']=rng.uniform(20,30,len(d)); d['PM10']=rng.uniform(40,60,len(d));d['CO']=rng.uniform(.1,.5,len(d))
    return d
def test_breakpoints():
    assert cpcb_sub_index('PM2.5',pd.Series([45])).iloc[0]==75
    assert abs(cpcb_sub_index('PM2.5',pd.Series([300])).iloc[0]-438.46)<.1
    assert cpcb_sub_index('PM10',pd.Series([600])).iloc[0]==500
def test_missing_pm():
    d=fixture();d[['PM2.5','PM10','NO2','SO2','NH3']]=np.nan
    assert CPCBSubIndexTransformer().fit_transform(d).AQI_calc.isna().all()
def test_dense_grid():
    d=fixture().drop(index=25);g=dense_hourly(d)
    assert len(g)==100 and pd.isna(g.loc[25,'PM2.5'])
def test_no_future_features():
    d=fixture();a,_=build_features(d)
    d.loc[70:,'PM2.5']=900;b,_=build_features(d)
    cols=[c for c in a if not c.startswith(('y_','naive_'))]
    pd.testing.assert_frame_equal(a.loc[:69,cols],b.loc[:69,cols])
def test_exact_target():
    f,aq=build_features(fixture())
    assert np.isclose(f.loc[30,'y_pm_24'],aq.loc[54,'PM2.5'],equal_nan=True)
def test_embargo():
    d=pd.DataFrame({'Datetime':pd.date_range('2018-01-01',periods=1000,freq='h')})
    tr,va=next(TemporalPanelSplitter(['2018-01-20'],val_days=2).split(d))
    assert d.Datetime.iloc[tr].max()+pd.Timedelta(hours=48)<d.Datetime.iloc[va].min()
