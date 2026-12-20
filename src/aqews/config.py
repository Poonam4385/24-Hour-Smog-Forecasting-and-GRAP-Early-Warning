from __future__ import annotations
 
import os
from dataclasses import dataclass, field
from pathlib import Path
 
POLLUTANTS = ["PM2.5", "PM10", "NO", "NO2", "NOx", "NH3", "CO", "SO2", "O3",
              "Benzene", "Toluene", "Xylene"]
 
# CPCB breakpoints as (concentration, index) knots. np.interp gives exact linear
# interpolation inside each band and caps at 500 beyond the last knot.
CPCB_BREAKPOINTS: dict[str, tuple[list[float], list[float]]] = {
    "PM2.5": ([0, 30, 60, 90, 120, 250, 380], [0, 50, 100, 200, 300, 400, 500]),
    "PM10":  ([0, 50, 100, 250, 350, 430, 510], [0, 50, 100, 200, 300, 400, 500]),
    "NO2":   ([0, 40, 80, 180, 280, 400, 520], [0, 50, 100, 200, 300, 400, 500]),
    "SO2":   ([0, 40, 80, 380, 800, 1600, 2400], [0, 50, 100, 200, 300, 400, 500]),
    "NH3":   ([0, 200, 400, 800, 1200, 1800, 2200], [0, 50, 100, 200, 300, 400, 500]),
    "CO":    ([0, 1, 2, 10, 17, 34, 51], [0, 50, 100, 200, 300, 400, 500]),
    "O3":    ([0, 50, 100, 168, 208, 748, 1028], [0, 50, 100, 200, 300, 400, 500]),
}
AVERAGING = {"PM2.5": "24h", "PM10": "24h", "NO2": "24h", "SO2": "24h", "NH3": "24h",
             "CO": "8h", "O3": "8h"}
AQI_CATEGORIES = [(50, "Good"), (100, "Satisfactory"), (200, "Moderate"),
                  (300, "Poor"), (400, "Very Poor"), (500, "Severe")]
 
# Physical plausibility limits (values above are instrument faults, not pollution)
HARD_LIMITS = {"PM2.5": 1000, "PM10": 2000, "NO": 1000, "NO2": 1000, "NOx": 2000,
               "NH3": 2000, "CO": 100, "SO2": 2000, "O3": 1000}
 
DIWALI_DATES = ["2015-11-11", "2016-10-30", "2017-10-19", "2018-11-07", "2019-10-27"]
COHORT = ["Delhi", "Gurugram", "Lucknow", "Patna", "Jaipur", "Ahmedabad", "Mumbai",
          "Kolkata", "Chennai", "Bengaluru"]
 
 
@dataclass(frozen=True)
class Settings:
    raw_dir: Path = Path("data/raw")
    interim_dir: Path = Path("data/interim/telemetry")
    processed_dir: Path = Path("data/processed")
    db_url: str = field(default_factory=lambda: os.environ["AQ_DB_URL"])
    horizons_h: tuple[int, ...] = (6, 12, 24)
    train_end: str = "2019-09-30 23:00"
    test_start: str = "2019-10-01 00:00"
    test_end: str = "2020-02-29 23:00"
    stress_start: str = "2020-03-01 00:00"      # lockdown distribution shift
    embargo_h: int = 48
    random_state: int = 42
