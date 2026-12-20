from __future__ import annotations
 
from collections.abc import Iterator
 
import numpy as np
import pandas as pd
 
from aqews.exceptions import LeakageError
 
 
class TemporalPanelSplitter:
    """Expanding-window folds defined by calendar cutoffs, applied to ALL stations at once.
    Training rows must have issue time <= cutoff - embargo, so no training target
    (issue time + horizon) can fall inside the validation window."""
 
    def __init__(self, cutoffs: list[str], val_days: int = 90, embargo_h: int = 48,
                 time_col: str = "Datetime") -> None:
        self.cutoffs = [pd.Timestamp(c) for c in cutoffs]
        self.val_days, self.embargo_h, self.time_col = val_days, embargo_h, time_col
 
    def get_n_splits(self, X=None, y=None, groups=None) -> int:
        return len(self.cutoffs)
 
    def split(self, X: pd.DataFrame, y=None, groups=None) -> Iterator[tuple[np.ndarray, np.ndarray]]:
        t = X[self.time_col]
        for val_start in self.cutoffs:
            val_end = val_start + pd.Timedelta(days=self.val_days)
            train_end = val_start - pd.Timedelta(hours=self.embargo_h)
            tr = np.flatnonzero(t.lt(train_end).to_numpy())
            va = np.flatnonzero((t.ge(val_start) & t.lt(val_end)).to_numpy())
            if len(tr) == 0 or len(va) == 0:
                raise LeakageError(f"Empty fold at cutoff {val_start}")
            if t.iloc[tr].max() + pd.Timedelta(hours=self.embargo_h) > val_start:
                raise LeakageError("Embargo violated")
            yield tr, va
 
 
# Inner tuning folds inside the training period, covering different seasons:
INNER_CUTOFFS = ["2018-10-01", "2019-01-01", "2019-04-01", "2019-07-01"]
