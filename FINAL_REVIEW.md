# Submission review — supplemented project
## Newly verified or produced from the existing measured results
- pytest: 6 passed (actual log reports/evidence/pytest.txt).
- Additional whole-day bootstrap confidence intervals for precision, recall, F1, R², skill: 720 rows in reports/metrics/additional_day_bootstrap_ci.csv; undefined draws reported honestly via valid_draws.
- PR-AUC bootstrap evidence: 120 additional rows of exact weighted average-precision whole-day CIs in reports/metrics/pr_auc_day_bootstrap_ci.csv.
- Explicit Severe and Very Poor+ episode onset metrics, with day-block CIs: reports/metrics/episode_lead_time_both_hazards.csv. Severe: 31/103 at 6h, 42/103 at 12h, 72/103 at 24h.
- SHAP feature-family aggregations and three sampled-case narratives: reports/metrics/shap_family_importance.csv, reports/shap_case_narratives.md. Family shares are sums of mean absolute feature contributions, not causal source shares.
- Optuna: eight trials each for 24h regression and Severe classification using exclusively pre-holdout calendar validation data; trial CSVs, best parameters and plots included. The original fixed-parameter final models and recorded dashboard remain unchanged, so this is tuning evidence, not a tuned final fit.
- All-city eligibility audit: reports/evidence/all_city_eligibility.csv. Ahmedabad/Mumbai and Kolkata have no eligible station, and no other qualifying West/East substitute was found using the specified training-only rule. Seven original cities retained; forced substitution across unrelated regions would violate the PRD. Alternative scope requires mentor approval.
- Figure guide, and Power BI-ready city and station CSV imports with approximate city-centre coordinates.
- Original actual report, HTML dashboard, models and recorded video retained as released.

## Windows automation
Open this folder in VS Code, then:
    powershell -ExecutionPolicy Bypass -File .\COMPLETE_REMAINING.ps1 -Tune
This reuses data/processed if present, otherwise runs the measured-data pipeline. It may require internet and several GB disk. Local PostgreSQL option (requires running Docker Desktop):
    powershell -ExecutionPolicy Bypass -File .\COMPLETE_REMAINING.ps1 -Tune -DockerWarehouse
Alternatively create a NEW empty PostgreSQL database, set AQ_DB_URL in the terminal (do not commit it), and use -Warehouse.
The warehouse script attempts full loading, SQL queries and views, forecast publication, 100-day AQI comparison, row counts and EXPLAIN. PostgreSQL server startup is prohibited in the preparation environment (AF_UNIX permission error). Therefore the SQL path is not execution-verified here; inspect the local logs and resolve failures, not mark it completed merely because the script exists. No database password is included in the ZIP.

## Still requires local/mentor steps
- Native Power BI: follow dashboard/POWER_BI_QUICK_STEPS.md, create PBIX, verify dynamic GRAP parameters / map / filters and compare SQL KPIs. CSVs and HTML are not a PBIX.
- PostgreSQL: verify actual successful outputs and parity, SQL view refresh, strict query 6 cross-check, both index access plans and dashboard-vs-SQL values. No claims of successful remote run.
- Original models not retuned with Optuna; regional coverage requirement not met. No manufactured weekly Git history, fresh clone run or external portal link.
- Walkthrough remains 7 min 51 s; add ~2 min 9 s of your own narration if strict 10 min required. Optional script in WALKTHROUGH_ADDENDUM.md.
- The original eight-page report predates supplemental metrics; attach FINAL_REVIEW.md as addendum. Historical fixed-model metrics in the recording and technical report remain correct. The 12 fitted model binaries are included in this portable ZIP, but excluded by .gitignore from a GitHub source repository as required by PRD. Raw data and feature store regenerated from Kaggle rather than committed.
