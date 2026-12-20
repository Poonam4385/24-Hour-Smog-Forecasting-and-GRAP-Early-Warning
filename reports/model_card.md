# Model card — actual quick run
Poonam Sunil Lonkar | Historical CPCB dataset (Kaggle v12), educational prototype.
Input: 2,589,083 source hours; 20 eligible stations in seven cities; three cities excluded using training-only coverage criteria.
Models: 6/12/24-hour LightGBM regression (log1p target), Seasonal Naive and Ridge comparisons; weighted LightGBM hazard classifiers. Fixed parameters; 80,000 training-row cap per fit. Training before 29 Sep 2019; holdout Oct 2019-Feb 2020; March onward stress. Threshold validation precedes holdout.
24-hour regression: RMSE 71.2874, MAE 44.2748 ug/m3; Seasonal Naive RMSE 81.4976; paired skill 12.528%. Severe recall 95.52%, precision 35.65%. Very Poor+ episode warning reliability: 105/194 (54.12%) at 24h. See actual metrics CSV for subgroup and other horizons.
Not intended for real public safety advice; missing meteorology, coverage, rare events, no calibration, forecast AQI proxy, false alarms, and unverified SQL/native BI are limitations. No Optuna tuning claimed.
