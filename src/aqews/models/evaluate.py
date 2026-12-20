from __future__ import annotations
 
import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, f1_score, mean_absolute_error,
                             precision_score, r2_score, recall_score)
 
 
def regression_report(y, pred, naive) -> dict[str, float]:
    rmse = float(np.sqrt(np.mean((pred - y) ** 2)))
    rmse_naive = float(np.sqrt(np.mean((naive - y) ** 2)))
    return {"rmse": rmse, "mae": float(mean_absolute_error(y, pred)), "r2": float(r2_score(y, pred)),
            "skill_vs_persistence": 1 - rmse / rmse_naive,
            "episode_mae": float(mean_absolute_error(y[y > 120], pred[y > 120]))}
 
 
def hazard_report(y_true, prob, threshold: float) -> dict[str, float]:
    alert = prob >= threshold
    return {"recall": recall_score(y_true, alert), "precision": precision_score(y_true, alert, zero_division=0),
            "f1": f1_score(y_true, alert), "pr_auc": average_precision_score(y_true, prob)}
 
 
def day_block_bootstrap(df: pd.DataFrame, metric, n_boot: int = 500, seed: int = 42):
    """Resample whole calendar days (all stations together) to respect temporal correlation.
    df needs columns: day, y, pred."""
    rng = np.random.default_rng(seed)
    days = df["day"].unique()
    groups = {d: g for d, g in df.groupby("day")}
    stats = [metric(pd.concat([groups[d] for d in rng.choice(days, len(days))]))
             for _ in range(n_boot)]
    return float(metric(df)), float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))
