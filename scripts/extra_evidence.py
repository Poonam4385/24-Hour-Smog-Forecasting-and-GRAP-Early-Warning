"""Extra reproducible evidence, preserves recorded dashboard and trained models."""
from pathlib import Path
import argparse, json
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, mean_squared_error
from lightgbm import LGBMRegressor,LGBMClassifier
ROOT=Path(__file__).resolve().parents[1]; R=ROOT/'reports'; M=R/'metrics'
p=argparse.ArgumentParser();p.add_argument('--data-root',type=Path,default=ROOT/'data');p.add_argument('--tune',action='store_true');a=p.parse_args()
P=a.data_root/'processed'
fc=pd.read_parquet(P/'forecasts.parquet');fc['day']=fc.target_time.dt.normalize()
rng=np.random.default_rng(42)
def percentile(x):
    x=x[np.isfinite(x)]
    return np.percentile(x,[2.5,97.5]).tolist() if len(x) else [np.nan,np.nan]
def div(a,b):return np.divide(a,b,out=np.full(np.shape(a),np.nan,dtype=float),where=b!=0)
rows=[]
for (period,h),d in fc.groupby(['period','horizon']):
    groups=[('overall',d)]+[(f'city:{k}',v) for k,v in d.groupby('City')]+[(f'season:{k}',v) for k,v in d.groupby('season')]
    for group,g in groups:
        for k in ['vp','sev']:
            z=g.dropna(subset=[f'y_{k}',f'p_{k}']).copy()
            if not len(z):continue
            y=z[f'y_{k}'].astype(bool);pred=z[f'p_{k}']>=z[f'threshold_{k}']
            d0=pd.DataFrame({'day':z.day,'tp':(y&pred).astype(int),'fp':(~y&pred).astype(int),'fn':(y&~pred).astype(int)}).groupby('day').sum().to_numpy()
            s=d0[rng.integers(0,len(d0),(500,len(d0)))].sum(axis=1);tp,fp,fn=s.T
            rec=div(tp,tp+fn);pre=div(tp,tp+fp);f1=div(2*tp,2*tp+fn+fp)
            for name,v in [('precision',pre),('recall',rec),('f1',f1)]:
                lo,hi=percentile(v);rows.append(dict(period=period,horizon=h,group=group,model=k,metric=name,ci_low=lo,ci_high=hi,valid_draws=int(np.isfinite(v).sum()),n_days=len(d0)))
        z=g.dropna(subset=['actual_pm','naive','ridge','lightgbm'])
        if len(z)<2:continue
        for k in ['naive','ridge','lightgbm']:
            x=pd.DataFrame({'day':z.day,'n':1,'y':z.actual_pm,'y2':z.actual_pm.astype(float)**2,'se':(z.actual_pm-z[k])**2,'base':(z.actual_pm-z.naive)**2}).groupby('day').sum().to_numpy()
            s=x[rng.integers(0,len(x),(500,len(x)))].sum(axis=1);n,y,y2,se,base=s.T
            for name,v in [('r2',1-div(se,y2-y*y/n)),('skill',1-np.sqrt(div(se,base)))]:
                lo,hi=percentile(v);rows.append(dict(period=period,horizon=h,group=group,model=k,metric=name,ci_low=lo,ci_high=hi,valid_draws=int(np.isfinite(v).sum()),n_days=len(x)))
pd.DataFrame(rows).to_csv(M/'additional_day_bootstrap_ci.csv',index=False)
# Separate severe and very-poor onset definitions, requiring complete 24 prior hours below threshold.
clean=pd.concat([pd.read_parquet(f,columns=['StationId','City','Datetime','AQI_calc']) for f in sorted(P.glob('clean_*.parquet'))],ignore_index=True).sort_values(['StationId','Datetime'])
lead=[]
for k,threshold in [('vp',301),('sev',401)]:
    prior=clean.AQI_calc.groupby(clean.StationId).transform(lambda x:x.shift().rolling(24,min_periods=24).max())
    ons=clean.loc[(prior<threshold)&(clean.AQI_calc>=threshold)&clean.Datetime.ge('2019-10-01')&clean.Datetime.lt('2020-03-01'),['StationId','Datetime']].rename(columns={'Datetime':'target_time'})
    for h in [6,12,24]:
        f=fc[(fc.period=='holdout')&(fc.horizon==h)]
        j=ons.merge(f[['StationId','target_time',f'p_{k}',f'threshold_{k}']],on=['StationId','target_time'],how='left')
        j['warned']=j[f'p_{k}'].ge(j[f'threshold_{k}']);j['day']=j.target_time.dt.normalize()
        b=j.groupby('day').warned.agg(['sum','size']).to_numpy()
        if len(b):
            s=b[rng.integers(0,len(b),(500,len(b)))].sum(axis=1);lo,hi=percentile(div(s[:,0],s[:,1]))
        else:lo=hi=np.nan
        lead.append(dict(hazard=k,horizon=h,onsets=len(j),available=j[f'p_{k}'].notna().sum(),warned=j.warned.sum(),reliability=j.warned.mean(),ci_low=lo,ci_high=hi))
pd.DataFrame(lead).to_csv(M/'episode_lead_time_both_hazards.csv',index=False)
# Family attribution from actual saved feature-level absolute TreeSHAP values.
def family(n):
    if n.startswith(('ratio_no2_nox','O3','SI_O3','NH3','SI_NH3')):return 'Secondary / photochemical'
    if n.startswith(('ratio_pm25_pm10','PM2.5','PM10','SI_PM','city_')):return 'Regional PM accumulation'
    if n.startswith(('hour_','dow_','month_','doy_','days_from','burn_','is_weekend')):return 'Temporal & seasonal'
    if n.startswith(('qc_','valid_frac','hours_since')):return 'Sensor / data quality'
    if n.startswith(('SO2','SI_SO2')):return 'Industrial plumes'
    if n.startswith(('NO','CO','SI_NO','SI_CO','Benzene','Toluene','Xylene')):return 'Vehicular combustion'
    return 'Composite / other'
sh=pd.read_csv(M/'shap_importance.csv');sh['family']=sh.feature.map(family)
s=sh.groupby(['horizon','family'],as_index=False).mean_abs_shap_log.sum()
s['share_of_sum_abs_feature_shap_pct']=100*s.mean_abs_shap_log/s.groupby('horizon').mean_abs_shap_log.transform('sum')
s.to_csv(M/'shap_family_importance.csv',index=False)
cases=pd.read_csv(M/'shap_cases.csv');cases['family']=cases.feature.map(family)
lines=['# Three sampled 24-hour prediction explanations','These are model associations on log1p(PM2.5), not physical source apportionment. Only the five stored largest absolute feature contributions per sample are shown.']
for (station,issued),g in list(cases[cases.horizon==24].groupby(['station','issued_at']))[:3]:
    lines.append(f'## {station} — {issued} IST')
    for r in g.itertuples():
        lines.append(f'- {r.feature} ({r.family}): {r.shap_log:+.4f}, '+('increases' if r.shap_log>0 else 'decreases')+' log-scale predicted concentration relative to the model baseline.')
(R/'shap_case_narratives.md').write_text('\n'.join(lines),encoding='utf-8')
print('Supplemental confidence intervals, severe lead time and SHAP family evidence generated.',flush=True)
if a.tune:
    import optuna
    # Validation-only study, no holdout rows and no change to recorded final models.
    names=json.loads((R/'evidence/feature_manifest.json').read_text());feats=list(names)
    cols=list(dict.fromkeys(['Datetime','hours_since_valid','y_pm_24','y_sev_24']+feats))
    data=pd.concat([pd.read_parquet(f,columns=cols) for f in sorted(P.glob('features_*.parquet'))],ignore_index=True)
    time=data.Datetime;target=time+pd.Timedelta(hours=24);usable=data.hours_since_valid.le(24)
    X=data[feats].rename(columns=names).astype('float32'); end=pd.Timestamp('2019-09-29');start=pd.Timestamp('2019-07-01')
    def pick(mask,n):
        idx=np.flatnonzero(mask);return np.sort(np.random.default_rng(42).choice(idx,min(n,len(idx)),replace=False))
    for model,ycol in [('regression','y_pm_24'),('severe','y_sev_24')]:
        y=data[ycol];tr=pick((time<start-pd.Timedelta(hours=48))&usable&y.notna(),40000);va=pick((time>=start)&(target<end)&usable&y.notna(),30000)
        assert target.iloc[tr].max()<start and target.iloc[va].max()<end
        if model=='severe' and (y.iloc[tr].nunique()<2 or y.iloc[va].nunique()<2):continue
        def objective(t):
            kw=dict(n_estimators=t.suggest_int('n_estimators',80,180),num_leaves=t.suggest_int('num_leaves',15,63),learning_rate=t.suggest_float('learning_rate',.03,.15,log=True),n_jobs=4,verbosity=-1,random_state=42)
            if model=='regression':
                m=LGBMRegressor(**kw).fit(X.iloc[tr],np.log1p(y.iloc[tr]));return np.sqrt(mean_squared_error(y.iloc[va],np.maximum(0,np.expm1(m.predict(X.iloc[va])))))
            w=(len(tr)-y.iloc[tr].sum())/y.iloc[tr].sum()
            m=LGBMClassifier(**kw,scale_pos_weight=w).fit(X.iloc[tr],y.iloc[tr]);return average_precision_score(y.iloc[va],m.predict_proba(X.iloc[va])[:,1])
        study=optuna.create_study(direction='minimize' if model=='regression' else 'maximize',sampler=optuna.samplers.TPESampler(seed=42));study.optimize(objective,n_trials=8)
        study.trials_dataframe().to_csv(M/f'optuna_{model}_validation_trials.csv',index=False)
        (M/f'optuna_{model}_best.json').write_text(json.dumps({'validation_only':True,'train_n':len(tr),'validation_n':len(va),'best_value':study.best_value,'best_params':study.best_params},indent=2))
        import matplotlib;matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        ax=study.trials_dataframe().plot(x='number',y='value',marker='o',legend=False,title=f'Optuna {model}: validation only')
        ax.set_ylabel('RMSE' if model=='regression' else 'Average precision');ax.figure.tight_layout();ax.figure.savefig(R/'figures'/f'optuna_{model}_history.png',dpi=140);plt.close(ax.figure)
        print('Optuna validation only',model,study.best_value,flush=True)
