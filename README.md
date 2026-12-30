# 24-Hour Smog Forecasting and GRAP Early Warning

Forecasts air pollution 6, 12 and 24 hours ahead from CPCB monitoring data, and shows threshold alerts in an offline dashboard. It is an educational replay of historical data, not an official advisory.

## Data
[Air Quality Data in India](https://www.kaggle.com/datasets/rohanrao/air-quality-data-in-india): 2,589,083 input rows, 20 eligible stations in seven cities.

## Method
LightGBM models, compared with a seasonal-naive baseline. Training is capped at 80,000 rows per fit.

## Result (24 hours ahead, holdout data)
| Model | RMSE (lower is better) |
|---|---|
| Seasonal naive | 81.50 |
| LightGBM | 71.29 |

## Run it (Windows, Python 3.10–3.12)

    .\RUN_WINDOWS.bat

This installs the libraries, downloads the data, trains the models and opens the dashboard. It needs internet, several GB of disk and preferably 16 GB of RAM. If the download fails, place the CSV files in `data/raw` and run it again.

## Where to look
- `dashboard/ICCC_Monitor.html`: dashboard
- `reports/Technical_Report.pdf`: technical report
- `reports/model_card.md`: model card
- `reports/metrics/`: detailed results
