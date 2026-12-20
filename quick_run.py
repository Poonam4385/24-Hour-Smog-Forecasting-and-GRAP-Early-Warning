"""One-command CPCB historical replay. No fabricated scores or pre-filled dashboard."""
import argparse, json, logging, sys, shutil, traceback, webbrowser, time, html
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, precision_score, recall_score, f1_score, average_precision_score, precision_recall_curve
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
import joblib
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
from aqews.config import POLLUTANTS, COHORT
from aqews.features.pipeline import dense_hourly, build_features, season, REGIONS
from aqews.aqi.cpcb import cpcb_sub_index
R=ROOT/'reports'; DATA=ROOT/'data'; RAW=DATA/'raw'; PRO=DATA/'processed'; MODELS=ROOT/'models'; DASH=ROOT/'dashboard'
START=pd.Timestamp('2019-10-01'); END=pd.Timestamp('2020-03-01'); TRAIN_END=START-pd.Timedelta(hours=48)
HORIZONS=(6,12,24)
def init():
    for p in [R,R/'metrics',R/'figures',R/'evidence',RAW,PRO,MODELS,DASH]:p.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',handlers=[logging.StreamHandler(),logging.FileHandler(R/'run_log.txt',mode='w',encoding='utf-8')])
def get_data():
    files=['stations.csv','station_hour.csv','station_day.csv','city_day.csv']
    if not all((RAW/f).exists() for f in files):
        import kagglehub
        logging.info('Downloading original CC0 CPCB Kaggle dataset; internet required.')
        folder=Path(kagglehub.dataset_download('rohanrao/air-quality-data-in-india'))
        for p in folder.rglob('*.csv'):shutil.copy2(p,RAW/p.name)
    missing=[f for f in files if not (RAW/f).exists()]
    if missing:raise FileNotFoundError(f'Missing {missing}; download Kaggle ZIP manually and extract into data/raw.')
    for f in files: logging.info('%s: %.1f MB',f,(RAW/f).stat().st_size/1e6)
def prepare():
    stations=pd.read_csv(RAW/'stations.csv',dtype={'StationId':str})
    if stations.StationId.duplicated().any():raise ValueError('Duplicate station IDs')
    hourly=pd.read_csv(RAW/'station_hour.csv',dtype={'StationId':str,**{p:'float32' for p in POLLUTANTS}},parse_dates=['Datetime'],usecols=['StationId','Datetime',*POLLUTANTS])
    raw_count=len(hourly)
    if hourly.Datetime.isna().any():raise ValueError('Invalid timestamps')
    hourly=hourly.merge(stations[['StationId','City']],on='StationId',how='left',validate='many_to_one')
    if hourly.City.isna().any():raise ValueError('Unknown station IDs')
    hourly=hourly[hourly.City.isin(COHORT)].copy()
    dup=int(hourly.duplicated(['StationId','Datetime']).sum())
    if dup:
        logging.warning('Found %d duplicate station hours; aggregating pollutant means.',dup)
        hourly=hourly.groupby(['StationId','Datetime','City'],as_index=False)[POLLUTANTS].mean()
    tr=hourly[hourly.Datetime<TRAIN_END]
    cov=tr.groupby(['StationId','City']).agg(first=('Datetime','min'),last=('Datetime','max'),valid=('PM2.5','count')).reset_index()
    cov['hours']=(cov['last']-cov['first']).dt.total_seconds()/3600+1
    cov['uptime']=cov.valid/cov.hours
    cov['eligible']=(cov.hours>=2*365*24)&(cov.uptime>=.70)
    cov.to_csv(R/'evidence/station_eligibility.csv',index=False)
    eligible=cov[cov.eligible]
    missing=sorted(set(COHORT)-set(eligible.City))
    if missing:logging.warning('Cities without eligible stations: %s. No undocumented substitutions.',missing)
    if eligible.empty:raise ValueError('No station satisfies the PRD eligibility criteria.')
    hourly=hourly[hourly.StationId.isin(eligible.StationId)]
    feat_paths=[]; clean_paths=[]
    # Process one city at a time to keep peer context intact and limit RAM.
    for i,(city,g) in enumerate(hourly.groupby('City')):
        logging.info('Preparing %s (%s source hours)',city,len(g))
        dense=dense_hourly(g)
        f,aq=build_features(dense)
        for c in f.select_dtypes(include='number'):
            if f[c].dtype.kind=='f':f[c]=f[c].astype('float32')
        keep=['StationId','City','Datetime','PM2.5','PM10','NO2','CO','SO2','O3','NH3','AQI_calc','prominent_pollutant','qc_flags','PM2.5_24h','PM10_24h','NO2_24h','SO2_24h','NH3_24h','CO_8h_max','O3_8h_max']
        a=PRO/f'features_{i}.parquet'; b=PRO/f'clean_{i}.parquet'
        f.to_parquet(a,index=False); aq[keep].to_parquet(b,index=False)
        feat_paths.append(a);clean_paths.append(b);del f,aq,dense
    counts={'raw_hour_rows':raw_count,'eligible_stations':len(eligible),'eligible_cities':sorted(eligible.City.unique()),'missing_cohort_cities':missing,'duplicate_cohort_rows':dup,'training_end_exclusive':str(TRAIN_END),'holdout_start':str(START),'holdout_end_exclusive':str(END)}
    for p in ['station_day.csv','city_day.csv','stations.csv']:
        counts[p+'_rows']=len(pd.read_csv(RAW/p,usecols=[0]))
    (R/'evidence/ingestion.json').write_text(json.dumps(counts,indent=2))
    del hourly
    return feat_paths,clean_paths,counts
def cut(y,p):
    if len(np.unique(y))<2:return .5
    precision,recall,t=precision_recall_curve(y,p)
    idx=np.where(recall[:-1]>=.75)[0]
    return float(t[idx[np.argmax(precision[idx])]]) if len(idx) else .5
def metrics(y,p):
    return dict(rmse=float(np.sqrt(mean_squared_error(y,p))),mae=float(mean_absolute_error(y,p)),r2=float(r2_score(y,p)) if len(y)>1 else np.nan)
def boot_reg(d,p):
    a=d.assign(se=(d.actual_pm-d[p])**2,ae=abs(d.actual_pm-d[p])).groupby('day').agg(se=('se','sum'),ae=('ae','sum'),n=('ae','size')).to_numpy()
    if not len(a):return [np.nan]*4
    rng=np.random.default_rng(42)
    draws=a[rng.integers(0,len(a),(500,len(a)))].sum(axis=1)
    return [*np.percentile(np.sqrt(draws[:,0]/draws[:,2]),[2.5,97.5]),*np.percentile(draws[:,1]/draws[:,2],[2.5,97.5])]
def hazard(y,p,t):
    z=p>=t
    return dict(precision=float(precision_score(y,z,zero_division=0)),recall=float(recall_score(y,z,zero_division=0)),f1=float(f1_score(y,z,zero_division=0)),pr_auc=float(average_precision_score(y,p)) if np.any(y==1) else np.nan)
def train(paths,cap):
    from lightgbm import LGBMRegressor,LGBMClassifier
    # Compact explicit feature whitelist; source AQI is never used.
    sample=pd.read_parquet(paths[0]); metadata=['StationId','City','region','season','Datetime','AQI_calc','PM2.5','hours_since_valid']
    allowed=[c for c in sample.select_dtypes(include='number') if not c.startswith(('y_','naive_')) and c not in ('AQI','qc_flags') and (c.startswith(('PM2.5','PM10','NO2','SO2','CO','O3','SI_','hour_','month_','dow_','doy_','ratio_','city_','qc_count','valid_frac','hours_since','burn_season','is_weekend','days_from')) or c=='AQI_calc')]
    # Keep a narrower feature subset for the quick route.
    feats=[c for c in allowed if not ('_roll' in c and ('_max' in c or '_std' in c)) and not ('_lag' in c and c.endswith(('lag2','lag3','lag48','lag72','lag168')))]
    assert not any(c.startswith(('y_','naive_')) for c in feats)
    cols=list(dict.fromkeys(metadata+feats+[f'{x}_{h}' for h in HORIZONS for x in ['y_pm','y_vp','y_sev','naive']]))
    del sample
    blocks=[]
    for p in paths:blocks.append(pd.read_parquet(p,columns=cols))
    d=pd.concat(blocks,ignore_index=True);del blocks
    names={c:c.replace('.','_') for c in feats}; X=d[feats].rename(columns=names).astype('float32')
    reports=[]; fc=[]; importance=[]; cases=[]; thresholds=[]
    (R/'evidence/feature_manifest.json').write_text(json.dumps(names,indent=2))
    t=d.Datetime; usable=d.hours_since_valid.le(24)
    rng=np.random.default_rng(42)
    def subset(idx):
        return np.sort(rng.choice(idx,cap,replace=False)) if len(idx)>cap else idx
    for h in HORIZONS:
        logging.info('Training horizon %s h',h)
        target=t+pd.Timedelta(hours=h)
        tr=(t<TRAIN_END)&usable
        assert target[tr].max()<START
        hold=(t>=START)&(target<END)&usable
        stress=(t>=END)&usable
        y=d[f'y_pm_{h}']
        i=subset(np.flatnonzero(tr&y.notna()))
        if not len(i):raise ValueError('No training targets')
        reg=LGBMRegressor(n_estimators=160,num_leaves=31,learning_rate=.08,n_jobs=4,verbosity=-1,random_state=42)
        reg.fit(X.iloc[i],np.log1p(y.iloc[i]))
        rc=[names[c] for c in feats if c.startswith(('PM2.5_lag','PM2.5_roll','hour_','month_'))]
        ridge=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),Ridge(alpha=10))
        ridge.fit(X.iloc[i][rc],y.iloc[i]);joblib.dump({'model':reg,'features':feats},MODELS/f'pm25_{h}h.joblib');joblib.dump({'model':ridge,'features':rc},MODELS/f'ridge_{h}h.joblib')
        classifiers={}
        for k in ('vp','sev'):
            z=d[f'y_{k}_{h}']
            # Calendar validation: April–June, July–September, separated by 48h.
            yp=[]; pp=[]
            for v0,v1 in [(pd.Timestamp('2019-04-01'),pd.Timestamp('2019-07-01')),(pd.Timestamp('2019-07-01'),TRAIN_END)]:
                a=subset(np.flatnonzero((t<v0-pd.Timedelta(hours=48))&usable&z.notna()))
                b=subset(np.flatnonzero((t>=v0)&(target<v1)&usable&z.notna()))
                if not len(a) or not len(b) or z.iloc[a].nunique()<2:continue
                w=(len(a)-z.iloc[a].sum())/z.iloc[a].sum()
                m=LGBMClassifier(n_estimators=120,num_leaves=31,learning_rate=.08,scale_pos_weight=w,n_jobs=4,verbosity=-1,random_state=42)
                m.fit(X.iloc[a],z.iloc[a]);yp.extend(z.iloc[b]);pp.extend(m.predict_proba(X.iloc[b])[:,1])
            th=cut(np.array(yp),np.array(pp)) if yp else .5
            a=subset(np.flatnonzero(tr&z.notna()))
            if not len(a) or z.iloc[a].nunique()<2:
                logging.warning('%sh %s unavailable: insufficient positive/negative training samples',h,k)
                classifiers[k]=(None,th);continue
            w=(len(a)-z.iloc[a].sum())/z.iloc[a].sum()
            m=LGBMClassifier(n_estimators=160,num_leaves=31,learning_rate=.08,scale_pos_weight=w,n_jobs=4,verbosity=-1,random_state=42)
            m.fit(X.iloc[a],z.iloc[a]);classifiers[k]=(m,th)
            joblib.dump({'model':m,'threshold':th,'features':feats},MODELS/f'{k}_{h}h.joblib')
            thresholds.append({'horizon':h,'hazard':k,'threshold':th,'validation_rows':len(yp),'validation_recall':hazard(np.array(yp),np.array(pp),th)['recall'] if yp else None})
        for period,mask in [('holdout',hold),('stress',stress)]:
            a=np.flatnonzero(mask)
            if not len(a):continue
            s=d.iloc[a][['StationId','City','region','season','Datetime','AQI_calc','PM2.5']].copy()
            s['target_time']=target.iloc[a].values;s['day']=s.target_time.dt.normalize();s['horizon']=h;s['period']=period
            s['actual_pm']=y.iloc[a].values;s['naive']=d.iloc[a][f'naive_{h}'].values
            s['ridge']=np.maximum(0,ridge.predict(X.iloc[a][rc]))
            s['lightgbm']=np.maximum(0,np.expm1(reg.predict(X.iloc[a])))
            for k,(m,th) in classifiers.items():
                s[f'y_{k}']=d.iloc[a][f'y_{k}_{h}'].values
                s[f'p_{k}']=m.predict_proba(X.iloc[a])[:,1] if m else np.nan;s[f'threshold_{k}']=th
            s['alert']=np.select([s.p_sev>=s.threshold_sev,s.p_vp>=s.threshold_vp],['Severe','Very Poor+'],default='None')
            for group,b in [('overall',s),*[(f'city:{k}',v) for k,v in s.groupby('City')],*[(f'season:{k}',v) for k,v in s.groupby('season')]]:
                b0=b.dropna(subset=['actual_pm','naive','ridge','lightgbm'])
                if len(b0)>1:
                    baseline=metrics(b0.actual_pm,b0.naive)['rmse']
                    for m in ['naive','ridge','lightgbm']:
                        mm=metrics(b0.actual_pm,b0[m]);ci=boot_reg(b0,m)
                        reports.append(dict(period=period,horizon=h,group=group,model=m,n=len(b0),**mm,skill=1-mm['rmse']/baseline if baseline else np.nan,rmse_lo=ci[0],rmse_hi=ci[1],mae_lo=ci[2],mae_hi=ci[3]))
                    for k in ('vp','sev'):
                        b1=b.dropna(subset=[f'y_{k}',f'p_{k}'])
                        if len(b1):reports.append(dict(period=period,horizon=h,group=group,model=k,n=len(b1),threshold=float(b1[f'threshold_{k}'].iloc[0]),**hazard(b1[f'y_{k}'].values,b1[f'p_{k}'].values,float(b1[f'threshold_{k}'].iloc[0]))))
            if period=='holdout':
                # TreeSHAP contributions directly from LightGBM on log1p scale.
                sel=np.linspace(0,len(a)-1,min(5000,len(a)),dtype=int)
                contributions=reg.predict(X.iloc[a[sel]],pred_contrib=True)[:,:-1]
                for c,val in zip(feats,np.abs(contributions).mean(axis=0)):importance.append({'horizon':h,'feature':c,'mean_abs_shap_log':float(val)})
                s['top_driver']='Not sampled'
                s.loc[s.index[sel],'top_driver']=np.array(feats)[np.abs(contributions).argmax(axis=1)]
                for j in np.argsort(-np.nan_to_num(s.p_sev.values[sel],nan=-1))[:5]:
                    for k in np.argsort(-np.abs(contributions[j]))[:5]:cases.append({'horizon':h,'station':s.iloc[sel[j]].StationId,'issued_at':str(s.iloc[sel[j]].Datetime),'feature':feats[k],'shap_log':float(contributions[j,k])})
            fc.append(s)
    metrics_df=pd.DataFrame(reports); fc_df=pd.concat(fc,ignore_index=True)
    metrics_df.to_csv(R/'metrics/model_metrics.csv',index=False);fc_df.to_parquet(PRO/'forecasts.parquet',index=False)
    pd.DataFrame(importance).to_csv(R/'metrics/shap_importance.csv',index=False);pd.DataFrame(cases).to_csv(R/'metrics/shap_cases.csv',index=False);pd.DataFrame(thresholds).to_csv(R/'metrics/thresholds.csv',index=False)
    return metrics_df,fc_df,pd.DataFrame(importance)
def outputs(clean_paths,counts,met,fc,imp):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    clean=pd.concat([pd.read_parquet(p) for p in clean_paths],ignore_index=True)
    clean['date']=clean.Datetime.dt.normalize();clean['hour']=clean.Datetime.dt.hour;clean['month']=clean.Datetime.dt.month;clean['season']=season(clean.Datetime)
    def save(name,title,draw):
        fig,ax=plt.subplots(figsize=(10,5));draw(ax);ax.set_title(title);fig.tight_layout();fig.savefig(R/'figures'/name,dpi=150);plt.close(fig)
    save('F1_diurnal.png','Median hourly PM2.5 by city',lambda ax:clean.groupby(['hour','City'])['PM2.5'].median().unstack().plot(ax=ax,ylabel='PM2.5 (µg/m³)'))
    save('F3_seasonal.png','Median PM2.5 by month',lambda ax:clean.groupby(['month','City'])['PM2.5'].median().unstack().plot(ax=ax,ylabel='PM2.5 (µg/m³)'))
    save('F5_correlations.png','Spearman pollutant correlations',lambda ax:heatmap(ax,clean[['PM2.5','PM10','NO2','CO','SO2','O3','NH3']].corr(method='spearman')))
    save('F8_sensor_uptime.png','Monthly station PM2.5 coverage (%)',lambda ax:heatmap(ax,clean.assign(ok=clean['PM2.5'].notna(),month=clean.Datetime.dt.to_period('M').astype(str)).groupby(['StationId','month']).ok.mean().unstack()*100,labels=False))
    save('F9_qc.png','Sensor quality flags (bitmask counts)',lambda ax:pd.Series({str(bit):int((clean.qc_flags.astype(int)&bit!=0).sum()) for bit in [1,2,4,8,16,32]}).plot.bar(ax=ax,ylabel='Flagged hours'))
    h=fc[(fc.horizon==24)&(fc.period=='holdout')]
    if len(h):
        s=h[h.StationId==h.StationId.value_counts().index[0]].sort_values('target_time').head(720)
        save('F10_forecast.png','24-hour actual and predicted PM2.5 (one station)',lambda ax:s.set_index('target_time')[['actual_pm','lightgbm','naive']].plot(ax=ax,ylabel='PM2.5 (µg/m³)'))
        b=h.dropna(subset=['y_sev','p_sev'])
        if len(b) and b.y_sev.nunique()>1:
            p,r,_=precision_recall_curve(b.y_sev,b.p_sev)
            save('F12_precision_recall.png','Severe hazard precision-recall curve',lambda ax:(ax.plot(r,p),ax.set_xlabel('Recall'),ax.set_ylabel('Precision')))
    if not imp.empty:
        save('F14_shap.png','24h TreeSHAP mean absolute contributions (log scale)',lambda ax:imp[imp.horizon==24].nlargest(15,'mean_abs_shap_log').sort_values('mean_abs_shap_log').set_index('feature').mean_abs_shap_log.plot.barh(ax=ax))
    # Observed daily station AQI, reporting and NAAQS breach summaries.
    d=clean[clean.hour==23].copy()
    limits={'PM2.5_24h':60,'PM10_24h':100,'NO2_24h':80,'SO2_24h':80,'NH3_24h':400,'CO_8h_max':2,'O3_8h_max':100}
    d['breach']=False
    for c,v in limits.items():d['breach']|=d[c].gt(v)
    d['reporting']=d.AQI_calc.notna()
    d['breach_reporting']=d.breach&d.reporting
    daily=d.groupby(['City','date']).agg(aqi=('AQI_calc','mean'),reporting=('reporting','sum'),breaches=('breach_reporting','sum')).reset_index()
    dom=(d.dropna(subset=['prominent_pollutant']).groupby(['City','date','prominent_pollutant']).size().rename('count').reset_index().sort_values('count',ascending=False).drop_duplicates(['City','date']))
    daily=daily.merge(dom[['City','date','prominent_pollutant']],on=['City','date'],how='left')
    uptime=clean.groupby(['City','date'])['PM2.5'].agg(['count','size']).reset_index();uptime['uptime']=100*uptime['count']/uptime['size']
    daily=daily.merge(uptime[['City','date','uptime']],on=['City','date'],how='left')
    daily.to_csv(DASH/'city_observed.csv',index=False);d[['StationId','City','date','AQI_calc','prominent_pollutant','breach','reporting']].to_csv(DASH/'station_observed.csv',index=False)
    # Targets from actual 24h issue horizon; forecast proxy is PM2.5 only.
    fc=fc.copy();fc['date']=fc.target_time.dt.normalize()
    st=fc[fc.period=='holdout'].groupby(['City','StationId','date','horizon']).agg(pm_pred=('lightgbm','mean'),pm_actual=('actual_pm','mean'),p_sev=('p_sev','max'),p_vp=('p_vp','max')).reset_index()
    st['pred_aqi']=cpcb_sub_index('PM2.5',st.pm_pred)
    st.to_csv(DASH/'station_forecasts.csv',index=False)
    # Episode reliability, exact issue/target and previous 24 consecutive hours below 301.
    cl=clean.sort_values(['StationId','Datetime'])
    aq=cl.AQI_calc; previous=aq.groupby(cl.StationId).shift(1)
    prevlow=previous.lt(301)&previous.notna()
    consecutive=prevlow.groupby(cl.StationId).transform(lambda s:s.rolling(24,min_periods=24).sum()).eq(24)
    episodes=cl.loc[aq.ge(301)&consecutive&(cl.Datetime>=START)&(cl.Datetime<END),['StationId','City','Datetime']].rename(columns={'Datetime':'target_time'})
    joined=episodes.merge(fc[fc.period=='holdout'][['StationId','target_time','horizon','p_vp','threshold_vp']],on=['StationId','target_time'],how='left')
    leads=[]
    for horizon in HORIZONS:
        j=joined[joined.horizon==horizon]
        warned=int((j.p_vp>=j.threshold_vp).sum())
        leads.append({'horizon':horizon,'episodes':len(episodes),'forecast_available':int(j.p_vp.notna().sum()),'warned':warned,'reliability':warned/len(episodes) if len(episodes) else np.nan})
    pd.DataFrame(leads).to_csv(R/'metrics/lead_time.csv',index=False)
    # Reconciliation with Kaggle source day AQI (not SQL parity).
    source=pd.read_csv(RAW/'station_day.csv',usecols=['StationId','Date','AQI'],dtype={'StationId':str},parse_dates=['Date'])
    rec=d[['StationId','date','AQI_calc']].merge(source,left_on=['StationId','date'],right_on=['StationId','Date'])
    rec=rec.dropna(subset=['AQI_calc','AQI']);rec['absolute_difference']=abs(rec.AQI_calc-rec.AQI)
    rec.to_csv(R/'metrics/source_aqi_reconciliation.csv',index=False)
    counts['source_reconciliation_n']=len(rec);counts['source_reconciliation_mae']=float(rec.absolute_difference.mean()) if len(rec) else None
    (R/'evidence/ingestion.json').write_text(json.dumps(counts,indent=2))
    # Dashboard includes holdout dates only; avoid excessive payload.
    daily=daily[(daily.date>=START)&(daily.date<END)]
    def records(x):
        return json.loads(x.to_json(orient='records',date_format='iso'))
    payload={'observed':records(daily),'stations':records(st),'metrics':records(met[(met.period=='holdout')&(met.group=='overall')]),'counts':counts,'lead':leads}
    template=(DASH/'dashboard_template.html').read_text(encoding='utf-8')
    packed=json.dumps(payload,allow_nan=True,default=str).replace('NaN','null').replace('</','<\\/')
    (DASH/'ICCC_Monitor.html').write_text(template.replace('__PAYLOAD__',packed),encoding='utf-8')
    overall=met[(met.period=='holdout')&(met.group=='overall')]
    # Real generated report, no prespecified performance claims.
    report=['# Urban Smog Early Warning — generated results','Poonam Sunil Lonkar | Historical CPCB data; research prototype','## Data coverage',json.dumps(counts,indent=2),'## Method','Station coverage >=70% and >=2 years in training; causal sensor QC; trailing CPCB windows; 48h embargo; fixed-parameter LightGBM, Ridge and seasonal naive. Training may be capped for laptop runtime. Holdout October 2019–February 2020; March onward stress. Weighted hazard classifiers; threshold selected using internal calendar folds.','## Holdout performance',overall.to_csv(index=False),'## Lead-time reliability',pd.DataFrame(leads).to_csv(index=False),'## Explainability','TreeSHAP is on model log1p prediction scale; not causal source attribution. See shap_importance.csv and shap_cases.csv.','## Limitations','No meteorology, no live deployment, city averaging and PM2.5-only forecast AQI proxy. Quick run does not establish PostgreSQL reconciliation, native Power BI/PBIX, full F1–F14 evidence, full Optuna tuning, or calibrated hazard probabilities. No claim of meeting acceptance targets without comparing results.']
    (R/'GENERATED_RESULTS.md').write_text('\n\n'.join(report),encoding='utf-8')
    (R/'recording_values.txt').write_text(overall.to_string(index=False)+'\n\n'+pd.DataFrame(leads).to_string(index=False),encoding='utf-8')
    report_html='<html><meta charset="utf-8"><title>Generated Technical Results</title><style>body{font-family:Arial;margin:35px;color:#183047}table{border-collapse:collapse;font-size:12px}td,th{border:1px solid #cbd5e1;padding:7px}img{max-width:780px;width:100%}h2{color:#12636f}@media print{img{max-width:100%;break-inside:avoid}}</style><h1>24-hour Smog Forecasting &amp; GRAP Early Warning</h1><p>Poonam Sunil Lonkar | L&amp;T Capstone | Historical replay</p><h2>Data coverage</h2><pre>'+html.escape(json.dumps(counts,indent=2))+'</pre><h2>Hold-out model results</h2>'+overall.round(4).to_html(index=False,escape=True,na_rep='N/A')+'<h2>Lead-time reliability</h2>'+pd.DataFrame(leads).round(4).to_html(index=False,escape=True,na_rep='N/A')+'<h2>Methods and limitations</h2><p>Calendar split with 48-hour embargo; causal sensor QC and trailing AQI windows. Model metrics on held-out historic data. The quick route uses fixed LightGBM hyperparameters, internal threshold selection, a standalone HTML dashboard and a PM2.5-only forecast AQI proxy. PostgreSQL and Power BI evidence still require validation.</p>'
    for img in sorted((R/'figures').glob('*.png')):report_html+='<h2>'+html.escape(img.stem)+'</h2><img src="figures/'+img.name+'">'
    (R/'technical_results.html').write_text(report_html+'</html>',encoding='utf-8')
    logging.info('Generated dashboard, metrics, figures, technical results and CSV exports.')
def heatmap(ax,mat,labels=True):
    im=ax.imshow(mat.to_numpy(dtype=float),aspect='auto',cmap='viridis')
    if labels:
        ax.set_xticks(range(len(mat.columns)),mat.columns,rotation=45,ha='right');ax.set_yticks(range(len(mat.index)),mat.index)
    ax.figure.colorbar(im,ax=ax)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--max-train-rows',type=int,default=180000,help='Maximum samples per estimator fit, sampled from training dates only.')
    args=parser.parse_args()
    init();get_data();paths,clean,counts=prepare();met,fc,imp=train(paths,args.max_train_rows);outputs(clean,counts,met,fc,imp)
    logging.info('FINISHED. Dashboard: %s',DASH/'ICCC_Monitor.html')
if __name__=='__main__':
    try:main()
    except Exception:
        logging.exception('RUN FAILED. No success claim.');raise
