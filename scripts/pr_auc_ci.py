"""Exact weighted average-precision CIs with 500 whole-day bootstrap draws."""
from pathlib import Path
import argparse,numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--data-root',type=Path,default=ROOT/'data');args=p.parse_args()
fc=pd.read_parquet(args.data_root/'processed/forecasts.parquet');fc['day']=fc.target_time.dt.normalize()
rng=np.random.default_rng(42);res=[]
for (period,h),df in fc.groupby(['period','horizon']):
    for group,g in [('overall',df)]+[(f'city:{k}',v) for k,v in df.groupby('City')]+[(f'season:{k}',v) for k,v in df.groupby('season')]:
        for k in ['vp','sev']:
            z=g.dropna(subset=[f'y_{k}',f'p_{k}']).sort_values(f'p_{k}',ascending=False)
            if len(z)==0:continue
            y=z[f'y_{k}'].to_numpy(dtype=float);prob=z[f'p_{k}'].to_numpy()
            d,_=pd.factorize(z.day);nd=d.max()+1
            ends=np.r_[np.flatnonzero(prob[:-1]!=prob[1:]),len(prob)-1]
            vals=[]
            for start in range(0,500,16):
                size=min(16,500-start)
                weights=rng.multinomial(nd,np.ones(nd)/nd,size=size)[:,d]
                tp=(weights*y).cumsum(axis=1)[:,ends]
                totals=weights.cumsum(axis=1)[:,ends]
                precision=np.divide(tp,totals,out=np.zeros_like(tp),where=totals>0)
                totalpos=tp[:,-1]
                increments=np.diff(tp,axis=1,prepend=0)
                numer=(increments*precision).sum(axis=1)
                vals.extend(np.divide(numer,totalpos,out=np.full(size,np.nan),where=totalpos>0))
            v=np.array(vals);good=v[np.isfinite(v)]
            ci=np.percentile(good,[2.5,97.5]) if len(good) else [np.nan,np.nan]
            res.append(dict(period=period,horizon=h,group=group,model=k,metric='pr_auc_average_precision',ci_low=ci[0],ci_high=ci[1],valid_draws=len(good),n_days=nd))
pd.DataFrame(res).to_csv(ROOT/'reports/metrics/pr_auc_day_bootstrap_ci.csv',index=False)
print('PR-AUC CI rows:',len(res))
