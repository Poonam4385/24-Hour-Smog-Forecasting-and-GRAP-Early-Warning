# Poonam Sunil Lonkar — Urban Smog Early Warning
## One-command launch (Windows, VS Code)
1. Extract the ZIP fully (do not open the BAT inside the archive).
2. In VS Code, open the extracted Poonam_Urban_Smog_Quick_Run folder.
3. Open Terminal -> New Terminal and type:
   ```powershell
   .\RUN_WINDOWS.bat
   ```
The launcher creates a virtual environment, installs the required libraries, downloads the original Kaggle CPCB dataset, runs the 6/12/24-hour models and writes the dashboard/results. It opens the HTML dashboard only after successful execution. Keep internet connected; allow several GB of free disk and preferably 16 GB RAM. Python 3.10–3.12 is recommended. First run can take substantial time depending on internet, CPU and RAM.
If Kaggle download fails, download https://www.kaggle.com/datasets/rohanrao/air-quality-data-in-india and extract all CSVs into data/raw; rerun. No Kaggle credential is stored. If already installed, rerun using:
   ```powershell
   .\.venv\Scripts\python.exe quick_run.py
   ```
For a lower-memory CPU quick route, pass --max-train-rows 80000. This caps fitting rows, not holdout evaluation. Document the cap.
## Ready to record immediately
A completed real-data quick run is included. Open dashboard/ICCC_Monitor.html now (no internet needed), reports/Technical_Report.pdf and RECORDING_SCRIPT.md. The raw CSVs and bulky feature stores are excluded; run the launcher to regenerate. Actual run: 2,589,083 input rows, 20 eligible stations in seven cities; 24-hour LightGBM RMSE 71.29 vs Seasonal Naive 81.50. Training capped at 80,000 rows per fit.

## Project video walkthrough
The recorded walkthrough is included at [walkthrough/Poonam_Lonkar_LT_Smart_City_Walkthrough.mp4](walkthrough/Poonam_Lonkar_LT_Smart_City_Walkthrough.mp4). On Windows, double-click OPEN_WALKTHROUGH.bat to play it. If the submission portal requires a video link, upload or host the MP4 separately and paste that link into the portal.

## After execution
- dashboard/ICCC_Monitor.html : interactive offline command dashboard. Choose city, report date, horizon, severe threshold and GRAP basis; print to PDF.
- reports/technical_results.html : actual technical results and figures; open and Print > Save as PDF if desired.
- reports/recording_values.txt : actual computed hold-out metrics and lead-time results. Narration script is RECORDING_SCRIPT.md.
- reports/metrics/model_metrics.csv, thresholds.csv, lead_time.csv, shap_importance.csv, shap_cases.csv: observed results.
- dashboard/city_observed.csv, station_observed.csv, station_forecasts.csv: import into Power BI Desktop if required.
- reports/evidence/ingestion.json, station_eligibility.csv and run_log.txt: actual data counts and logs.
- reports/figures: 14 atmospheric EDA and evaluation charts, plus supplemental Optuna plots.
- src, sql, scripts: underlying package and original PRD-derived warehouse scripts.
## Important: submission status
This is a *quick executable submission candidate*, not a verified complete L&T submission. The original dataset was successfully downloaded and the quick pipeline ran here; genuine outputs are included. The launcher regenerates the results on your PC. The standalone HTML is a practical recording dashboard, not a PBIX/Tableau workbook. Native Power BI, PostgreSQL parity/EXPLAIN, formal figure requirements, tuned final models, full per-prediction family attribution, Git history, and the full formal PRD compliance remain unverified or incomplete. Do not claim these items are complete. See CHECKLIST.md. The provided DAX references and SQL scripts are starting points.
The project is an educational historical replay, not an official advisory.

## Supplemental validation and automation
Read [FINAL_REVIEW.md](FINAL_REVIEW.md) for the additional actual tests, Severe episode warning reliability, confidence intervals, SHAP families/case narratives, Optuna validation experiments, city-eligibility audit and remaining limitations. Power BI import tables and steps are included in dashboard/. Run `COMPLETE_REMAINING.bat` for supplemental local steps or `COMPLETE_REMAINING.ps1` as described in FINAL_REVIEW.md for database automation. The earlier “submission status” reflects the original recorded quick-run release; the final review supersedes it for the supplemental evidence.
