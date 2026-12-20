# Urban Smog Early Warning — generated results

Poonam Sunil Lonkar | Historical CPCB data; research prototype

## Data coverage

{
  "raw_hour_rows": 2589083,
  "eligible_stations": 20,
  "eligible_cities": [
    "Bengaluru",
    "Chennai",
    "Delhi",
    "Gurugram",
    "Jaipur",
    "Lucknow",
    "Patna"
  ],
  "missing_cohort_cities": [
    "Ahmedabad",
    "Kolkata",
    "Mumbai"
  ],
  "duplicate_cohort_rows": 0,
  "training_end_exclusive": "2019-09-29 00:00:00",
  "holdout_start": "2019-10-01 00:00:00",
  "holdout_end_exclusive": "2020-03-01 00:00:00",
  "station_day.csv_rows": 108035,
  "city_day.csv_rows": 29531,
  "stations.csv_rows": 230,
  "source_reconciliation_n": 24408,
  "source_reconciliation_mae": 24.432604064241232
}

## Method

Station coverage >=70% and >=2 years in training; causal sensor QC; trailing CPCB windows; 48h embargo; fixed-parameter LightGBM, Ridge and seasonal naive. Training may be capped for laptop runtime. Holdout October 2019–February 2020; March onward stress. Weighted hazard classifiers; threshold selected using internal calendar folds.

## Holdout performance

period,horizon,group,model,n,rmse,mae,r2,skill,rmse_lo,rmse_hi,mae_lo,mae_hi,threshold,precision,recall,f1,pr_auc
holdout,6,overall,naive,65392,81.31996386765982,48.86521911621094,0.3719412684440613,0.0,70.55868695732454,94.41390444251078,44.26901157286606,55.11359121047218,,,,,
holdout,6,overall,ridge,65392,66.77132735126658,42.65313720703125,0.5765658617019653,0.17890608682598175,59.24894371661218,75.66922429265102,39.24283176552676,46.90630161979704,,,,,
holdout,6,overall,lightgbm,65392,62.70067945750261,37.38657461956293,0.6266205657840422,0.22896326467210748,55.48987096760111,71.01020761620126,34.11154486601175,41.26863187568093,,,,,
holdout,6,overall,vp,68575,,,,,,,,,0.8712375033157066,0.9853284671532847,0.924272509414584,0.953824412647942,0.9954361908174659
holdout,6,overall,sev,68575,,,,,,,,,0.714723389759512,0.8870362651104627,0.9420097388224878,0.9136968656075569,0.9763960059388461
holdout,12,overall,naive,65295,81.37740611842148,48.917240142822266,0.37118709087371826,0.0,70.57139560900288,94.514308019336,44.290711824725015,55.26607887508624,,,,,
holdout,12,overall,ridge,65295,70.86909559841652,45.26435089111328,0.5230997800827026,0.12913056610225593,62.10579304134785,81.19609372389078,41.31263733053489,50.021428616104636,,,,,
holdout,12,overall,lightgbm,65295,68.17470189029743,41.236773866486466,0.5586732542588095,0.162240416079511,59.278452730822245,78.61631396596236,37.47613875390874,45.95508933234488,,,,,
holdout,12,overall,vp,68467,,,,,,,,,0.6497525683844897,0.9276620568957826,0.925470729202328,0.9265650974276362,0.9835208171262816
holdout,12,overall,sev,68467,,,,,,,,,0.4534233423507718,0.6924345722454366,0.9291722000885347,0.7935227773927289,0.9086100434993762
holdout,24,overall,naive,65092,81.49758851397844,49.02540969848633,0.36968904733657837,0.0,71.21986185189576,93.12062016631839,44.39630104023235,54.5803349109177,,,,,
holdout,24,overall,ridge,65092,75.24072370668858,49.17205810546875,0.4627563953399658,0.07677361896685675,66.75948004600953,84.12249113119978,45.11691816031421,53.91696361781953,,,,,
holdout,24,overall,lightgbm,65092,71.28740959534203,44.27481875479461,0.517729118092346,0.12528197588184053,62.260604905044495,81.6477464541113,40.53619234024951,48.4678020379113,,,,,
holdout,24,overall,vp,68148,,,,,,,,,0.3372472473579471,0.719073347265406,0.9670619687414314,0.824831174905721,0.9354660607476402
holdout,24,overall,sev,68148,,,,,,,,,0.13422956370284575,0.35653996800353066,0.9552172627845108,0.5192624432571405,0.6697163550330516


## Lead-time reliability

horizon,episodes,forecast_available,warned,reliability
6,194,194,5,0.02577319587628866
12,194,194,28,0.14432989690721648
24,194,194,105,0.5412371134020618


## Explainability

TreeSHAP is on model log1p prediction scale; not causal source attribution. See shap_importance.csv and shap_cases.csv.

## Limitations

No meteorology, no live deployment, city averaging and PM2.5-only forecast AQI proxy. Quick run does not establish PostgreSQL reconciliation, native Power BI/PBIX, full F1–F14 evidence, full Optuna tuning, or calibrated hazard probabilities. No claim of meeting acceptance targets without comparing results.