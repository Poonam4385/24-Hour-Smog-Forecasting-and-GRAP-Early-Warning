from __future__ import annotations
 
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
 
from aqews.config import DIWALI_DATES
 
 
class CyclicalTimeEncoder(BaseEstimator, TransformerMixin):
    def __init__(self, time_col: str = "Datetime") -> None:
        self.time_col = time_col
 
    def fit(self, X: pd.DataFrame, y=None) -> "CyclicalTimeEncoder":
        self.diwali_ = pd.to_datetime(pd.Series(DIWALI_DATES)).to_numpy()
        return self
 
    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.copy()
        t = X[self.time_col]
        for name, value, period in [("hour", t.dt.hour, 24), ("dow", t.dt.dayofweek, 7),
                                    ("month", t.dt.month - 1, 12), ("doy", t.dt.dayofyear - 1, 366)]:
            X[f"{name}_sin"] = np.sin(2 * np.pi * value / period).astype("float32")
            X[f"{name}_cos"] = np.cos(2 * np.pi * value / period).astype("float32")
        days = (t.dt.normalize().to_numpy()[:, None] - self.diwali_[None, :]) / np.timedelta64(1, "D")
        nearest = days[np.arange(len(days)), np.abs(days).argmin(axis=1)]
        X["days_from_diwali"] = np.clip(nearest, -30, 30).astype("float32")
        md = t.dt.month * 100 + t.dt.day
        X["burn_season"] = md.between(1015, 1130).astype("int8")
        X["is_weekend"] = (t.dt.dayofweek >= 5).astype("int8")
        return X
 
 
class LagRollingFeatureBuilder(BaseEstimator, TransformerMixin):
    """Requires a dense hourly grid sorted by (station, time): shift(k) == k clock hours."""
 
    def __init__(self, columns: list[str], lags=(1, 2, 3, 6, 12, 24, 48, 72, 168),
                 windows=(6, 24, 72), station_col: str = "StationId") -> None:
        self.columns, self.lags, self.windows, self.station_col = columns, lags, windows, station_col
 
    def fit(self, X: pd.DataFrame, y=None) -> "LagRollingFeatureBuilder":
        return self
 
    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        g = X.groupby(self.station_col, sort=False, observed=True)[self.columns]
        feats = {}
        for k in self.lags:
            lagged = g.shift(k)
            for c in self.columns:
                feats[f"{c}_lag{k}"] = lagged[c]
        for w in self.windows:
            roll = g.rolling(w, min_periods=max(1, w // 2))
            mean, std, mx = roll.mean(), roll.std(), roll.max()
            for frame, stat in ((mean, "mean"), (std, "std"), (mx, "max")):
                frame = frame.reset_index(level=0, drop=True).loc[X.index]
                for c in self.columns:
                    feats[f"{c}_roll{w}_{stat}"] = frame[c]
        for c in self.columns:
            feats[f"{c}_chg24"] = X[c] - feats[f"{c}_lag24"]
        return pd.concat([X, pd.DataFrame(feats, index=X.index).astype("float32")], axis=1)
 
 
class SourceRatioTransformer(BaseEstimator, TransformerMixin):
    def fit(self, X: pd.DataFrame, y=None) -> "SourceRatioTransformer":
        return self
 
    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.copy()
        X["ratio_pm25_pm10"] = (X["PM2.5"] / X["PM10"].replace(0, np.nan)).clip(0, 1.1)
        X["ratio_no2_nox"] = (X["NO2"] / X["NOx"].replace(0, np.nan)).clip(0, 1.5)
        return X
