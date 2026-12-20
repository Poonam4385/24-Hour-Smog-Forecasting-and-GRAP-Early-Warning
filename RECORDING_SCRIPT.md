# 10-minute walkthrough — read after the successful run
**Before recording:** Open VS Code, terminal run log, dashboard/ICCC_Monitor.html, reports/technical_results.html and reports/recording_values.txt. Replace bracketed values with actual outputs. Do not read placeholder values as facts.
## 0:00–0:50 — introduction
Hello, I am Poonam Sunil Lonkar. My capstone is a historical 24-hour urban smog forecasting and GRAP early-warning research prototype. Its objective is to anticipate elevated particulate pollution at monitoring stations and present interpretable warnings.
## 0:50–1:45 — data and scope
Show data/raw and ingestion.json. I used the public CPCB hourly and daily dataset compiled on Kaggle, covering historical measurements between 2015 and 2020. The eligible cohort contains seven eligible cities and 20 eligible stations. Cities not meeting training coverage were explicitly listed rather than silently included.
## 1:45–2:55 — preparation and AQI
Show src/aqews and feature_manifest.json. We build a dense hourly station grid, flag impossible, flatline and isolated extreme sensor measurements and use causal features. CPCB-like AQI uses trailing particulate/gas averaging and minimum-data rules; the original source AQI is not fed into the forecasting model. Show the source reconciliation figures; do not describe this as Python-SQL reconciliation.
## 2:55–4:45 — validation and model results
Show reports/recording_values.txt. The training cutoff includes a 48-hour embargo before October 2019. October to February is the hold-out and March onward is stress. The models predict 6, 12 and 24 hours ahead. Compare the 24-hour Seasonal Naive, Ridge and LightGBM RMSE/MAE. Read actual values RMSE 71.29 and MAE 44.27 for LightGBM, compared with baseline RMSE 81.50; the RMSE skill is 12.5%; mention if LightGBM failed to beat a baseline. For the 24-hour Severe classifier, recall is 95.52% and precision is 35.65%; false alarms are a material limitation. The Very Poor+ onset warning reliability is 54.12% at 24 hours. Show actual threshold values.
## 4:45–5:45 — atmospheric EDA and explainability
Show diurnal and seasonal curves and SHAP graph. Explain patterns visible in the actual charts. TreeSHAP values describe model contributions on the log1p scale; they are not definitive causal source measurements.
## 5:45–8:15 — command dashboard
Open ICCC_Monitor.html. Select a city and date, preferably 3 November 2019 where available. Show observed AQI, exceedances, severe hotspots, dominant pollutant, uptime and simulated GRAP stage. Switch from observed to forecast proxy, use the 24-hour horizon, change the severe threshold, select another date and inspect station forecasts and evaluation. PM2.5-only AQI is explicitly a proxy, not a forecast of full CPCB AQI. Demonstrate lead-time reliability if populated.
## 8:15–9:15 — engineering and limitations
Show repository and SQL scripts. This quick implementation generates actual forecasts and CSV outputs; SQL execution/parity and native BI validation are not claimed unless separately completed. Explain that missing meteorological data, rare extremes, station coverage and non-calibrated probability may affect accuracy.
## 9:15–10:00 — conclusion
Summarize actual performance and limitations from the generated report. This is a historical research and educational prototype; simulated GRAP stages are not official advisories. Thank you.
