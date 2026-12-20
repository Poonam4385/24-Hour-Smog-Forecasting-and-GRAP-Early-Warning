from __future__ import annotations
 
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
 
from aqews.config import AQI_CATEGORIES, AVERAGING, CPCB_BREAKPOINTS
 
 
def cpcb_sub_index(pollutant: str, conc: pd.Series) -> pd.Series:
    xs, ys = CPCB_BREAKPOINTS[pollutant]
    values = np.interp(conc.to_numpy(dtype="float64"), xs, ys)   # caps at 500 above last knot
    return pd.Series(np.where(conc.isna(), np.nan, values), index=conc.index)
 
 
def aqi_category(aqi: pd.Series) -> pd.Series:
    bins = [-np.inf] + [b for b, _ in AQI_CATEGORIES]
    labels = [name for _, name in AQI_CATEGORIES]
    return pd.cut(aqi, bins=bins, labels=labels)
 
 
class CPCBSubIndexTransformer(BaseEstimator, TransformerMixin):
    """Adds trailing 24 h / 8 h concentrations, sub-indices, AQI, category and prominent
    pollutant. Uses only the current and previous hours, so outputs are valid features."""
 
    def __init__(self, station_col: str = "StationId", time_col: str = "Datetime") -> None:
        self.station_col = station_col
        self.time_col = time_col
 
    def fit(self, X: pd.DataFrame, y=None) -> "CPCBSubIndexTransformer":
        return self
 
    def _roll(self, X: pd.DataFrame, col: str, window: str, min_obs: int, how: str = "mean") -> np.ndarray:
        s = X.set_index(self.time_col).groupby(self.station_col, sort=False, observed=True)[col]
        r = getattr(s.rolling(window, min_periods=min_obs), how)()
        return r.to_numpy()          # X is sorted by (station, time), so order is preserved
 
    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.copy()
        si_cols = []
        for pol, period in AVERAGING.items():
            if period == "24h":
                X[f"{pol}_24h"] = self._roll(X, pol, "24h", 16)
                conc_col = f"{pol}_24h"
            else:
                X[f"{pol}_8h"] = self._roll(X, pol, "8h", 6)
                X[f"{pol}_8h_max"] = self._roll(X, f"{pol}_8h", "24h", 1, how="max")
                conc_col = f"{pol}_8h_max"
            X[f"SI_{pol}"] = cpcb_sub_index(pol, X[conc_col])
            si_cols.append(f"SI_{pol}")
        si = X[si_cols]
        valid = si.notna().sum(axis=1).ge(3) & (X["SI_PM2.5"].notna() | X["SI_PM10"].notna())
        X["AQI_calc"] = np.floor(si.max(axis=1) + 0.5).where(valid)
        X["AQI_category"] = aqi_category(X["AQI_calc"])
        X["prominent_pollutant"] = si.fillna(-1).idxmax(axis=1).str.replace("SI_", "", regex=False).where(valid)
        return X
