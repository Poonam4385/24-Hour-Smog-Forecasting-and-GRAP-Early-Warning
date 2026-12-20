"""Generate supplementary atmospheric plots and formal eight-page report from actual outputs."""
from pathlib import Path
import sys,json,html
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from aqews.config import DIWALI_DATES
from aqews.features.pipeline import season,REGIONS
R=ROOT/'reports';P=ROOT/'data/processed';F=R/'figures'
def main():
    clean=pd.concat([pd.read_parquet(p) for p in sorted(P.glob('clean_*.parquet'))],ignore_index=True)
    clean['hour']=clean.Datetime.dt.hour;clean['month']=clean.Datetime.dt.month;clean['season']=season(clean.Datetime);clean['region']=clean.City.map(REGIONS);clean['date']=clean.Datetime.dt.normalize()
    def plot(name,title,fn):
        fig,ax=plt.subplots(figsize=(10,4.8));fn(ax);ax.set_title(title);fig.tight_layout();fig.savefig(F/name,dpi=155);plt.close(fig)
    d=clean[clean.hour.isin([22,23,0,1,2,3,4,5,6,11,12,13,14,15,16])].copy();d['period']=np.where(d.hour.isin([11,12,13,14,15,16]),'day','night')
    b=d.groupby(['region','month','period'])['PM2.5'].median().unstack();b['ratio']=b.night/b.day.replace(0,np.nan)
    plot('F2_night_day.png','Night/day PM2.5 median ratio (proxy, not measured inversion)',lambda ax:(b.ratio.unstack(0).plot(ax=ax),ax.axhline(1,color='gray',ls='--'),ax.set_ylabel('Night/day ratio')))
    dd=clean[(clean.City=='Delhi')&(clean.hour==23)].groupby('date').AQI_calc.mean()
    if len(dd):
        calendar=dd.to_frame('AQI');calendar['year']=calendar.index.year;calendar['day']=calendar.index.dayofyear;p=calendar.pivot(index='year',columns='day',values='AQI').reindex(columns=range(1,367))
        def cal(ax):
            im=ax.imshow(p,aspect='auto',vmin=0,vmax=500,cmap='RdYlGn_r');ax.set_yticks(range(len(p.index)),p.index);ax.set_xlabel('Day of year');ax.figure.colorbar(im,ax=ax,label='AQI')
        plot('F4_calendar.png','Delhi historic mean station AQI at 23:00',cal)
    r=clean['PM2.5']/clean.PM10.replace(0,np.nan);rr=clean.assign(ratio=r).dropna(subset=['ratio']);rr=rr[rr.City.isin(['Delhi','Jaipur','Chennai'])]
    plot('F6_source_ratio.png','PM2.5/PM10 signature by city (source proxy)',lambda ax:(rr.boxplot(column='ratio',by='City',ax=ax,showfliers=False),ax.axhline(.4,ls='--',c='#64748b'),ax.axhline(.6,ls='--',c='#64748b'),ax.set_ylabel('Fine-particle ratio'),ax.figure.suptitle('')))
    di=[]
    for dt in pd.to_datetime(DIWALI_DATES):
        t=clean[(clean.City.isin(['Delhi','Lucknow']))&(clean.Datetime.between(dt-pd.Timedelta(days=5),dt+pd.Timedelta(days=5)))].copy()
        t['relative_hour']=(t.Datetime-dt).dt.total_seconds()/3600;di.append(t[['City','relative_hour','PM2.5']])
    di=pd.concat(di)
    if len(di):plot('F7_diwali.png','Diwali-relative PM2.5 across available years',lambda ax:(di.groupby(['relative_hour','City'])['PM2.5'].median().unstack().plot(ax=ax),ax.axvline(0,color='orange',ls='--'),ax.set_ylabel('PM2.5 (ug/m3)')))
    fc=pd.read_parquet(P/'forecasts.parquet');hz=fc[(fc.horizon==24)&(fc.period=='holdout')].dropna(subset=['actual_pm','lightgbm']).copy();hz['residual']=hz.lightgbm-hz.actual_pm;hz['hour']=hz.target_time.dt.hour
    plot('F11_residuals.png','24-hour forecast residual by target hour',lambda ax:(hz.groupby('hour').residual.median().plot.bar(ax=ax,color='#127b88'),ax.axhline(0,color='black'),ax.set_ylabel('Predicted minus actual (ug/m3)')))
    lead=pd.read_csv(R/'metrics/lead_time.csv')
    plot('F13_lead_time.png','Episode warning reliability (including unavailable forecasts)',lambda ax:(ax.bar(lead.horizon.astype(str),100*lead.reliability.fillna(0),color='#147e8b'),ax.set_ylim(0,100),ax.set_xlabel('Forecast horizon (hours)'),ax.set_ylabel('Warned onsets (%)')))
    # Robustness classification from daily rolling station observations; historical proxy.
    d=clean[clean.hour==23].copy().sort_values(['StationId','Datetime']);d['ratio']=d['PM2.5_24h']/d['PM10_24h'].replace(0,np.nan)
    for c in ['CO_8h_max','NO2_24h']:
        d[c+'_median30']=d.groupby('StationId')[c].transform(lambda x:x.shift(1).rolling(30,min_periods=15).median())
    dust=d.prominent_pollutant.eq('PM10')&d.ratio.le(.4)&d.CO_8h_max.le(d.CO_8h_max_median30)&d.NO2_24h.le(d.NO2_24h_median30)
    smog=d.prominent_pollutant.eq('PM2.5')&d.ratio.ge(.6)&d.CO_8h_max.gt(d.CO_8h_max_median30)
    d['episode_type']=np.select([dust,smog],['Dust proxy','Combustion proxy'],'Mixed/uncertain')
    # Daily observed type assigned only for retrospective evaluation, never a model input.
    hz['date']=hz.target_time.dt.normalize()
    z=hz.merge(d[['StationId','date','episode_type']],on=['StationId','date'],how='left')
    summary=z.groupby('episode_type').residual.agg(n='size',mae=lambda x:abs(x).mean(),rmse=lambda x:np.sqrt((x*x).mean())).reset_index()
    summary.to_csv(R/'metrics/dust_smog.csv',index=False)
    make_report(summary)
def make_report(summary):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
    from reportlab.lib.enums import TA_LEFT
    from xml.sax.saxutils import escape
    cfg=json.loads((R/'evidence/ingestion.json').read_text());m=pd.read_csv(R/'metrics/model_metrics.csv');lead=pd.read_csv(R/'metrics/lead_time.csv');th=pd.read_csv(R/'metrics/thresholds.csv')
    o=m[(m.period=='holdout')&(m.group=='overall')]
    style=getSampleStyleSheet();style.add(ParagraphStyle(name='BodyA',fontName='Helvetica',fontSize=10.2,leading=15,spaceAfter=8,textColor=colors.HexColor('#233647')));style.add(ParagraphStyle(name='HeadingA',fontName='Helvetica-Bold',fontSize=18,leading=22,spaceAfter=15,textColor=colors.HexColor('#0f6472')))
    story=[]
    def title(t):story.append(Paragraph(escape(t),style['HeadingA']))
    def p(t):story.append(Paragraph(escape(str(t)),style['BodyA']))
    def table(df,columns):
        d=df[columns].copy().round(3).fillna('N/A'); data=[columns]+d.astype(str).values.tolist()
        t=Table(data,repeatRows=1,colWidths=[500/len(columns)]*len(columns));t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#174b62')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),8),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#eef5f7')]),('BOTTOMPADDING',(0,0),(-1,0),7),('VALIGN',(0,0),(-1,-1),'TOP')]))
        story.append(t);story.append(Spacer(1,10))
    def image(n):
        x=F/n
        if x.exists():story.append(Image(str(x),width=495,height=237));story.append(Spacer(1,8))
    def page():story.append(PageBreak())
    title('24-Hour Smog Episode Forecasting & GRAP Early-Warning System')
    p('Technical results report | Poonam Sunil Lonkar | L&T Smart World & Communication data science intern capstone')
    p('This historical replay uses the CPCB dataset compiled by Rohan Rao. It estimates hourly PM2.5 and Very Poor+/Severe hazards at station level, with 6-, 12- and 24-hour horizons.')
    p(f"Actual input: {cfg['raw_hour_rows']:,} station-hour source rows; {cfg['eligible_stations']} eligible stations across {len(cfg['eligible_cities'])} cities. Excluded due to training eligibility: {', '.join(cfg['missing_cohort_cities']) or 'none'}.")
    table(o[(o.horizon==24)&o.model.isin(['naive','ridge','lightgbm'])],['model','n','rmse','mae','skill'])
    p('The table shows measured common-sample hold-out performance, not a guarantee of future performance. A positive skill score means lower RMSE than Seasonal Naive.')
    p('The dashboard is a standalone HTML implementation. Native Power BI/Tableau and PostgreSQL parity have not been completed. This report does not claim those acceptance criteria are met.')
    page();title('1. Data foundation and sensor quality')
    p('Input source: station_hour.csv, stations.csv, station_day.csv and city_day.csv. Pollutant concentrations are in ug/m3 except CO (mg/m3). Hourly issues are IST. The training-only eligibility rule requires at least two years of history and 70% PM2.5 coverage.')
    p('Eligible cities: '+', '.join(cfg['eligible_cities'])+'. No undocumented replacement cities were introduced.')
    p('Dense station-hour indexing preserves clock-time lags. QC flags negative/hard-limit values, flat-lines, uncorroborated spikes, particulate inconsistency and saturation; short gaps may be forward-filled for predictors only.')
    image('F8_sensor_uptime.png');p('Uptime heatmap: coverage varies by station and calendar month; absent values are not interpreted as clean air.')
    page();title('2. AQI engine and observed pollution')
    p('Trailing 24-hour averages for PM2.5, PM10, NO2, SO2, NH3 and maximum trailing eight-hour CO/O3; at least 16 or 6 valid hours respectively and at least three sub-indices including a particulate sub-index. The PRD piecewise interpolated scale is capped at 500.')
    p(f"Source daily AQI comparison: {cfg.get('source_reconciliation_n',0):,} matched nonnull station-days; source-AQI MAE {cfg.get('source_reconciliation_mae') if cfg.get('source_reconciliation_mae') is not None else 'N/A'}. The source comparison is not Python-vs-SQL parity; source calculation/rounding conventions may differ.")
    image('F1_diurnal.png');p('Median hourly curves describe historical station readings by city; no meteorological attribution is established.')
    page();title('3. Seasonal and atmospheric patterns')
    image('F3_seasonal.png');image('F6_source_ratio.png')
    p('Seasonal medians and fine-particle ratios show observed variation. A concentration ratio is a source signature proxy, not quantitative chemical source apportionment.')
    page();title('4. Leak-free forecasting evaluation')
    p('Train issues exclusively before 2019-09-29 (48-hour embargo). Evaluation October 2019-February 2020; target and issue must both be inside hold-out. March onward is held aside for stress. Seasonal Naive predicts the same hour of the preceding day; Ridge and log-target LightGBM use causal features. Fits capped at 80,000 training rows in this quick run.')
    table(o[o.model.isin(['naive','ridge','lightgbm'])],['horizon','model','rmse','mae','rmse_lo','rmse_hi','skill'])
    p('RMSE confidence limits use 500 whole-day bootstrap samples. The head-to-head sample excludes rows with missing actuals or baseline forecasts. Hyperparameters are fixed; Optuna optimisation is not claimed.')
    image('F10_forecast.png')
    page();title('5. Hazard classifications and lead time')
    p('Class-weighted binary models use target computed AQI of >=301 and >=401. Decision thresholds use two earlier calendar validation blocks, selecting best precision subject to recall >=0.75 when feasible; probability calibration is not claimed.')
    table(o[o.model.isin(['vp','sev'])],['horizon','model','n','threshold','precision','recall','f1','pr_auc'])
    table(lead,['horizon','episodes','forecast_available','warned','reliability'])
    p('Episode onsets require a valid sequence of 24 prior hours below 301. The denominator includes eligible onsets with no available forecast; this is a conservative warning-reliability estimate.')
    image('F13_lead_time.png')
    page();title('6. Explainability and robustness')
    image('F14_shap.png')
    p('TreeSHAP is obtained from LightGBM for a sample of hold-out predictions on the log1p scale. It describes model contribution, not a causal physical pollution process.')
    table(summary,['episode_type','n','mae','rmse'])
    p('Dust/combustion labels are retrospective heuristic signatures from particulate ratios and trailing station gas medians; mixed includes uncertain or missing data.')
    page();title('7. Command monitor, limitations and next steps')
    p('The interactive local dashboard includes report date, city and horizon selection, severe probability threshold, observed/forecast basis, four simulated GRAP thresholds, station drill-down, and observed vs forecast charts. Forecast AQI is only a PM2.5 proxy. GRAP official applicability is Delhi-NCR; simulation is educational.')
    p('Limitations: seven eligible cities rather than ten, no measured meteorology, historical network changes, fixed hyperparameters, uncalibrated classifier probabilities, sampled TreeSHAP, incomplete confidence intervals and no production deployment.')
    p('Pending: true PostgreSQL load, query execution, EXPLAIN and Python/SQL parity; native BI workbook; full PRD figure styling and SHAP family case studies; additional tuning, city substitutions and verified final portal links. Do not claim these items as finished.')
    p('References: CPCB National AQI (2014-15), NAAQS (18 Nov 2009), Rohan Rao Kaggle Air Quality Data in India, supplied L&T PRD; CAQM revised GRAP schedule September 2026; see references.md for links.')
    def footer(c,doc):
        c.setStrokeColor(colors.HexColor('#1b7c8a'));c.line(42,42,553,42);c.setFont('Helvetica',8);c.setFillColor(colors.HexColor('#4b6271'));c.drawString(42,28,'Poonam Sunil Lonkar | Research and education prototype');c.drawRightString(553,28,str(doc.page))
    SimpleDocTemplate(str(R/'Technical_Report.pdf'),pagesize=A4,leftMargin=42,rightMargin=42,topMargin=42,bottomMargin=56).build(story,onFirstPage=footer,onLaterPages=footer)
if __name__=='__main__':main()
