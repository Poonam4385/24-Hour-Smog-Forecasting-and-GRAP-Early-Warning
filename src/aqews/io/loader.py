from __future__ import annotations
 
from pathlib import Path
 
import pandas as pd
 
from aqews.config import COHORT, POLLUTANTS
from aqews.exceptions import DataIngestionError, SchemaValidationError
from aqews.logging_config import get_logger
 
log = get_logger(__name__)
DTYPES = {"StationId": "category", **{p: "float32" for p in POLLUTANTS},
          "AQI": "float32", "AQI_Bucket": "category"}
 
 
class ChunkedTelemetryLoader:
    """Streams station_hour.csv in chunks so the full file never sits in RAM as float64."""
 
    def __init__(self, raw_dir: Path, out_dir: Path, chunksize: int = 300_000,
                 cohort_only: bool = False) -> None:
        self.raw_dir, self.out_dir = raw_dir, out_dir
        self.chunksize, self.cohort_only = chunksize, cohort_only
 
    def load_stations(self) -> pd.DataFrame:
        path = self.raw_dir / "stations.csv"
        if not path.exists():
            raise DataIngestionError(f"{path} not found")
        return pd.read_csv(path, dtype={"StationId": "string"})
 
    def run(self) -> dict[str, int]:
        stations = self.load_stations()[["StationId", "City", "State"]]
        keep = set(stations.loc[stations["City"].isin(COHORT), "StationId"]) if self.cohort_only else None
        path = self.raw_dir / "station_hour.csv"
        stats = {"rows_read": 0, "rows_written": 0}
        reader = pd.read_csv(path, dtype=DTYPES, parse_dates=["Datetime"],
                             chunksize=self.chunksize)
        for i, chunk in enumerate(reader, start=1):
            missing = set(DTYPES) - set(chunk.columns)
            if missing:
                raise SchemaValidationError(f"Missing columns: {sorted(missing)}")
            stats["rows_read"] += len(chunk)
            chunk["StationId"] = chunk["StationId"].astype("string")
            if keep is not None:
                chunk = chunk[chunk["StationId"].isin(keep)]
            chunk = chunk.merge(stations, on="StationId", how="left")
            chunk["year"] = chunk["Datetime"].dt.year.astype("int16")
            chunk.to_parquet(self.out_dir, partition_cols=["City", "year"], index=False)
            stats["rows_written"] += len(chunk)
            log.info("Chunk %d: %s rows | %.0f MB in memory", i, f"{len(chunk):,}",
                     chunk.memory_usage(deep=True).sum() / 1e6)
        log.info("Ingestion finished: %s", stats)
        return stats
