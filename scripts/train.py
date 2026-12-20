"""Fit 3 horizons; tune and select thresholds strictly before the holdout.
Run only after prepare.py. Outputs contain actual metrics, not illustrative values.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from lightgbm import LGBMRegressor,LGBMClassifier
from aqews.models.evaluate import regression_report,hazard_report,day_block_bootstrap
from aqews.models.split import TemporalPanelSplitter, INNER_CUTOFFS
from aqews.aqi.cpcb import cpcb_sub_index

P=Path('data/processed'); R=Path('reports/metrics');R.mkdir(parents=True,exist_ok=True)
f=pd.read_parquet(P/'features.parquet')
# NO source AQI, labels, future data, or original station metadata in feature matrix.
cols=[c for c in f.select_dtypes(include='number') if not c.startswith(('y_','naive_')) and c not in ('AQI','year')]
assert 'AQI' not in cols and all(not c.startswith('y_') for c in cols)
# Stable names for LightGBM; preserve scientific names in manifest.
features={c:c.replace('.','_') for c in cols}
X=f[cols].rename(columns=features).astype('float32')
issue=f.Datetime
test_start=pd.Timestamp('2019-10-01')
test_end=pd.Timestamp('2020-03-01')
train_mask=(issue<test_start-pd.Timedelta(hours=48)) & f.hours_since_valid.le(24)
print('Training issue cutoff strictly before',test_start-pd.Timedelta(hours=48))
reports=[]; forecasts=[]
def threshold(y,p):
    precision,recall,t=precision_recall_curve(y,p)
    candidates=np.flatnonzero(recall[:-1]>=.75)
    return float(t[candidates[np.argmax(precision[candidates])]]) if len(candidates) else .5
def model_classifier(y):
    positives=float(y.sum()); negatives=len(y)-positives
    if positives==0 or negatives==0: raise ValueError('Insufficient class variation')
    return LGBMClassifier(n_estimators=300,num_leaves=31,learning_rate=.05,scale_pos_weight=negatives/positives,verbosity=-1,n_jobs=4,random_state=42)
for h in (6,12,24):
    target=issue+pd.Timedelta(hours=h)
    hold=(issue>=test_start)&(target<test_end)&f.hours_since_valid.le(24)
    stress=(issue>=test_end)&f.hours_since_valid.le(24)
    y=f[f'y_pm_{h}']
    fit=train_mask&y.notna()
    assert target[fit].max()<test_start
    # Train selected fixed-parameter main model and baselines. Optuna research helper provided separately.
    ridge=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),Ridge(alpha=10))
    # Use a narrower baseline feature family for feasible memory.
    rc=[c for c in X if ('PM2_5_lag' in c or 'PM2_5_roll' in c or c in ['hour_sin','hour_cos','month_sin','month_cos'])]
    ridge.fit(X.loc[fit,rc],y[fit])
    reg=LGBMRegressor(n_estimators=400,num_leaves=31,learning_rate=.05,n_jobs=4,verbosity=-1,random_state=42)
    reg.fit(X.loc[fit],np.log1p(y[fit]))
    joblib.dump({'model':reg,'features':cols},f'models/lgbm_pm_{h}.joblib')
    joblib.dump({'model':ridge,'features':rc},f'models/ridge_{h}.joblib')
    classifier={}
    for name in ('vp','sev'):
        z=f[f'y_{name}_{h}']; m=train_mask&z.notna()
        idx=np.flatnonzero(m); sub=f.iloc[idx]
        pred=[]; ys=[]
        for tr,va in TemporalPanelSplitter(INNER_CUTOFFS).split(sub):
            a,b=idx[tr],idx[va]
            # keep validation targets strictly inside original training period
            b=b[target.iloc[b]<test_start-pd.Timedelta(hours=24)]
            if len(b)==0 or z.iloc[a].nunique()<2: continue
            cm=model_classifier(z.iloc[a]); cm.fit(X.iloc[a],z.iloc[a])
            pred.extend(cm.predict_proba(X.iloc[b])[:,1]);ys.extend(z.iloc[b])
        cut=threshold(np.array(ys),np.array(pred)) if len(set(ys))==2 else .5
        c=model_classifier(z[m]);c.fit(X.loc[m],z[m])
        classifier[name]=(c,cut)
        joblib.dump({'model':c,'threshold':cut,'features':cols},f'models/lgbm_{name}_{h}.joblib')
    for period,mask in [('holdout',hold),('stress',stress)]:
        s=f.loc[mask,['StationId','City','region','season','Datetime']].copy()
        s['target_time']=target[mask];s['horizon_h']=h;s['period']=period
        s['actual_pm']=y[mask];s['naive']=f.loc[mask,f'naive_{h}']
        s['ridge']=np.maximum(0,ridge.predict(X.loc[mask,rc]))
        s['pm25_pred']=np.maximum(0,np.expm1(reg.predict(X.loc[mask])))
        for name,(c,cut) in classifier.items():
            s[f'y_{name}']=f.loc[mask,f'y_{name}_{h}'];s[f'p_{name}']=c.predict_proba(X.loc[mask])[:,1];s[f'threshold_{name}']=cut
        s['alert_level']=np.select([s.p_sev>=s.threshold_sev,s.p_vp>=s.threshold_vp],['Severe','Very Poor+'],default='None')
        s['day']=s.target_time.dt.normalize()
        for group,block in [('overall',s),*[(f'city:{k}',v) for k,v in s.groupby('City')],*[(f'season:{k}',v) for k,v in s.groupby('season')]]:
            b=block.dropna(subset=['actual_pm','naive','ridge','pm25_pred'])
            if len(b)>1:
                for name in ['naive','ridge','pm25_pred']:
                    a=b.actual_pm.to_numpy();p=b[name].to_numpy();n=b.naive.to_numpy()
                    rmse=float(np.sqrt(np.mean((a-p)**2))); nr=float(np.sqrt(np.mean((a-n)**2)))
                    mae=float(np.mean(abs(a-p)))
                    # Day bootstrap via sufficient statistics avoids repeated dataframe copies.
                    agg=b.assign(se=(b.actual_pm-b[name])**2,ae=abs(b.actual_pm-b[name])).groupby('day').agg(se=('se','sum'),ae=('ae','sum'),n=('ae','size')).to_numpy()
                    rng=np.random.default_rng(42); draws=agg[rng.integers(0,len(agg),(500,len(agg)))].sum(axis=1)
                    ci=np.percentile(np.sqrt(draws[:,0]/draws[:,2]),[2.5,97.5])
                    reports.append(dict(period=period,horizon=h,group=group,model=name,n=len(b),rmse=rmse,mae=mae,skill_vs_naive=1-rmse/nr if nr else np.nan,rmse_ci_low=ci[0],rmse_ci_high=ci[1]))
            for name in ('vp','sev'):
                b=block.dropna(subset=[f'y_{name}',f'p_{name}'])
                if b[f'y_{name}'].nunique()==2:
                    reports.append(dict(period=period,horizon=h,group=group,model=name,n=len(b),threshold=float(b[f'threshold_{name}'].iloc[0]),**hazard_report(b[f'y_{name}'],b[f'p_{name}'],float(b[f'threshold_{name}'].iloc[0]))))
        forecasts.append(s)
    print('Finished horizon',h)
pd.DataFrame(reports).to_csv(R/'model_metrics.csv',index=False)
pd.concat(forecasts).to_parquet(P/'forecasts.parquet',index=False)
Path(R/'feature_manifest.json').write_text(json.dumps(features,indent=2))
