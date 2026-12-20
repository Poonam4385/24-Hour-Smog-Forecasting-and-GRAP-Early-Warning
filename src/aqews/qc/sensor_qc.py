from __future__ import annotations
 
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
 
from aqews.config import HARD_LIMITS
from aqews.logging_config import get_logger
 
log = get_logger(__name__)
NEGATIVE, HARD_LIMIT, FLATLINE, ISOLATED_SPIKE, PM_INCONSISTENT, SATURATION = 1, 2, 4, 8, 16, 32
 
 
class SensorQualityController(BaseEstimator, TransformerMixin):
    """Causal sensor QC. Removes faults, keeps corroborated extreme pollution events."""
 
    def __init__(self, spike_ratio: float = 4.0, mad_k: float = 6.0, flat_hours: int = 6,
                 corroboration_share: float = 0.5) -> None:
        self.spike_ratio = spike_ratio
        self.mad_k = mad_k
        self.flat_hours = flat_hours
        self.corroboration_share = corroboration_share
 
    def fit(self, X: pd.DataFrame, y=None) -> "SensorQualityController":
        return self
 
    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.copy()
        flags = np.zeros(len(X), dtype="int16")
        g = X.groupby("StationId", sort=False, observed=True)
 
        for col, limit in HARD_LIMITS.items():
            neg, high = X[col] < 0, X[col] > limit
            flags |= (np.where(neg, NEGATIVE, 0) | np.where(high, HARD_LIMIT, 0)).astype("int16")
            X.loc[neg | high, col] = np.nan
 
        for col in ("PM2.5", "PM10"):
            std = g[col].transform(lambda s: s.rolling(self.flat_hours, min_periods=self.flat_hours).std())
            flat = std.eq(0)
            flags |= np.where(flat, FLATLINE, 0).astype("int16")
            X.loc[flat, col] = np.nan
 
        # Isolated-spike test on PM2.5 using trailing (past-only) statistics
        prev = g["PM2.5"].shift(1)
        med = prev.groupby(X["StationId"], observed=True).transform(
            lambda s: s.rolling(24, min_periods=12).median())
        mad = (prev - med).abs().groupby(X["StationId"], observed=True).transform(
            lambda s: s.rolling(24, min_periods=12).median())
        elevated = (X["PM2.5"] > self.spike_ratio * med) & (X["PM2.5"] > med + self.mad_k * mad)
        # Corroboration: share of OTHER stations in the same city also elevated at this hour
        hot = (X["PM2.5"] > 2 * med).astype("float32")
        keys = [X["City"], X["Datetime"]]
        hot_peers = hot.groupby(keys, observed=True).transform("sum") - hot
        reporting = X["PM2.5"].notna().astype("int16")
        n_peers = reporting.groupby(keys, observed=True).transform("sum") - reporting
        corroborated = (n_peers > 0) & (hot_peers >= self.corroboration_share * n_peers)
        pm10_up = (X["PM10"] > 2 * g["PM10"].shift(1)).fillna(False)
        isolated = elevated.fillna(False) & ~corroborated & ~pm10_up
        flags |= np.where(isolated, ISOLATED_SPIKE, 0).astype("int16")
        X.loc[isolated, "PM2.5"] = np.nan
 
        bad_pair = X["PM2.5"] > 1.1 * X["PM10"]
        flags |= np.where(bad_pair, PM_INCONSISTENT, 0).astype("int16")
        X.loc[bad_pair, ["PM2.5", "PM10"]] = np.nan
 
        sat = X["PM2.5"].ge(985) & X.groupby("StationId", sort=False)["PM2.5"].shift(1).ge(985)
        flags |= np.where(sat, SATURATION, 0).astype("int16")
        X["qc_flags"] = flags
        counts = {name: int(((flags & bit) > 0).sum())
                  for name, bit in [("negative", NEGATIVE), ("hard_limit", HARD_LIMIT),
                                    ("flatline", FLATLINE), ("isolated_spike", ISOLATED_SPIKE),
                                    ("pm_inconsistent", PM_INCONSISTENT)]}
        log.info("QC flags set: %s", counts)
        return X
