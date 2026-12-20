from __future__ import annotations
 
import numpy as np
import pandas as pd
import shap
 
FAMILY_BY_TOKEN = {
    "NO": "Vehicular combustion", "NO2": "Vehicular combustion", "NOx": "Vehicular combustion",
    "CO": "Vehicular combustion", "Benzene": "Vehicular combustion", "Toluene": "Vehicular combustion",
    "Xylene": "Vehicular combustion", "SO2": "Industrial plumes",
    "PM2.5": "Regional PM accumulation", "PM10": "Regional PM accumulation", "O3": "Secondary / photochemical", "NH3": "Secondary / photochemical",
}
SPECIAL = {"ratio_pm25_pm10": "Regional PM accumulation", "ratio_no2_nox": "Secondary / photochemical"}
TEMPORAL = ("hour_", "dow_", "month_", "doy_", "season", "days_from_diwali", "burn_season", "is_weekend")
 
 
def feature_family(name: str) -> str:
    if name in SPECIAL:
        return SPECIAL[name]
    if name.startswith(TEMPORAL):
        return "Temporal & seasonal"
    if name.startswith(("hours_since", "valid_frac", "qc_")):
        return "Sensor / data quality"
    if name.startswith("city_"):
        return "Regional PM accumulation"
    token = name.removeprefix("SI_").split("_")[0]     # "PM2.5_lag24" -> "PM2.5", "SI_CO" -> "CO"
    return FAMILY_BY_TOKEN.get(token, "Other")          # e.g. AQI_calc -> "Other" (composite)
 
 
class AtmosphericExplainer:
    def __init__(self, booster, feature_names: list[str]) -> None:
        self.explainer = shap.TreeExplainer(booster)
        self.families = np.array([feature_family(f) for f in feature_names])
 
    def family_attribution(self, X: pd.DataFrame) -> pd.DataFrame:
        sv = self.explainer(X).values                         # (rows, features), log-space for regression
        fam = pd.DataFrame(sv, columns=self.families).T.groupby(level=0).sum().T
        positive = fam.clip(lower=0)
        share = positive.div(positive.sum(axis=1).replace(0, np.nan), axis=0) * 100
        out = pd.DataFrame(index=X.index)
        ranked = share.to_numpy().argsort(axis=1)[:, ::-1]
        cols = share.columns.to_numpy()
        out["driver_family_1"] = cols[ranked[:, 0]]
        out["driver_family_1_pct"] = share.to_numpy()[np.arange(len(share)), ranked[:, 0]].round(1)
        out["driver_family_2"] = cols[ranked[:, 1]]
        out["driver_family_2_pct"] = share.to_numpy()[np.arange(len(share)), ranked[:, 1]].round(1)
        return out
