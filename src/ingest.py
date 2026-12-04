"""Data ingestion: chunked read, state filter, time parsing, cleaning, dedup, quality report.

Implements R0.1–R0.5.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

KAGGLE_CMD = "kaggle datasets download -d sobhanmoosavi/us-accidents -p data/raw --unzip"
FLAG_COLS = ["Junction", "Traffic_Signal", "Stop", "Crossing", "Roundabout", "Give_Way", "Railway"]


def read_state_chunks(csv_path: str | Path, state: str, columns: list[str], chunksize: int) -> pd.DataFrame:
    """Read the raw CSV in chunks, keeping only ``columns`` and rows of ``state``. Implements R0.1."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Raw data not found at {path}. Download it with:\n  {KAGGLE_CMD}")
    parts = []
    for chunk in pd.read_csv(path, usecols=columns, chunksize=chunksize, low_memory=False):
        parts.append(chunk[chunk["State"] == state])
    if not parts:
        return pd.DataFrame(columns=columns)
    return pd.concat(parts, ignore_index=True)


def parse_times(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Parse mixed-format ``Start_Time`` and add year/month/hour/weekday. Implements R0.2.

    Returns the frame without unparseable rows and the number of rows dropped.
    """
    out = df.copy()
    out["Start_Time"] = pd.to_datetime(out["Start_Time"], format="mixed", errors="coerce")
    bad = int(out["Start_Time"].isna().sum())
    out = out[out["Start_Time"].notna()].copy()
    out["year"] = out["Start_Time"].dt.year.astype("int16")
    out["month"] = out["Start_Time"].dt.month.astype("int8")
    out["hour"] = out["Start_Time"].dt.hour.astype("int8")
    out["weekday"] = out["Start_Time"].dt.day_of_week.astype("int8")
    return out, bad


def clean_coords(df: pd.DataFrame, bbox: dict[str, list[float]]) -> tuple[pd.DataFrame, dict[str, int]]:
    """Drop rows with missing coordinates or outside the state bounding box. Implements R0.3 AC1."""
    missing = df["Start_Lat"].isna() | df["Start_Lng"].isna()
    lat, lon = df["Start_Lat"], df["Start_Lng"]
    inside = lat.between(*bbox["lat"]) & lon.between(*bbox["lon"])
    outside = ~missing & ~inside
    kept = df[~missing & inside].copy()
    kept = kept.rename(columns={"Start_Lat": "lat", "Start_Lng": "lon"})
    return kept, {"missing_coordinates": int(missing.sum()), "outside_bbox": int(outside.sum())}


def auto_bbox(df: pd.DataFrame, pad_deg: float) -> dict[str, list[float]]:
    """Bounding box from the state's own records: 0.05%-99.95% quantiles, padded. Implements R0.3 AC1, A31.

    Used for a state with no profile in the config; it only removes gross coordinate errors
    (records far outside the bulk of the state's points).
    """
    lat, lon = df["Start_Lat"].dropna(), df["Start_Lng"].dropna()
    return {"lat": [round(float(lat.quantile(0.0005)) - pad_deg, 3), round(float(lat.quantile(0.9995)) + pad_deg, 3)],
            "lon": [round(float(lon.quantile(0.0005)) - pad_deg, 3), round(float(lon.quantile(0.9995)) + pad_deg, 3)]}


def drop_duplicates(df: pd.DataFrame, keys: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Drop exact duplicates on ``keys`` (first kept) and report them by year × Source. Implements R0.3 AC2."""
    dup = df.duplicated(subset=keys, keep="first")
    report = (df[dup].groupby(["year", "Source"]).size().rename("count").reset_index())
    return df[~dup].copy(), report


def normalise_types(df: pd.DataFrame) -> pd.DataFrame:
    """Cast flags to bool, Severity to int8 and text columns to str. Implements R0.4."""
    out = df.copy()
    for col in FLAG_COLS:
        if col in out.columns:
            out[col] = out[col].astype(str).str.lower().eq("true")
    out["Severity"] = out["Severity"].astype("int8")
    for col in ["ID", "Source", "Street", "City", "County", "Weather_Condition", "Sunrise_Sunset"]:
        if col in out.columns:
            out[col] = out[col].astype("string")
    return out.drop(columns=["State"], errors="ignore")


def quality_tables(df: pd.DataFrame, drops: dict[str, int], dups: pd.DataFrame) -> pd.DataFrame:
    """Build the long-format data-quality table. Implements R0.5 AC1–AC2."""
    rows: list[dict[str, Any]] = []

    def add(table: str, series: pd.Series) -> None:
        for key, val in series.items():
            k1, k2 = (key if isinstance(key, tuple) else (key, ""))
            rows.append({"table": table, "dim1": k1, "dim2": k2, "count": int(val)})

    add("rows_per_year", df.groupby("year").size())
    add("rows_per_source", df.groupby("Source").size())
    add("rows_per_severity", df.groupby("Severity").size())
    add("year_x_source", df.groupby(["year", "Source"]).size())
    add("source_x_severity", df.groupby(["Source", "Severity"]).size())
    add("dropped", pd.Series(drops))
    if len(dups):
        add("duplicates_year_x_source", dups.set_index(["year", "Source"])["count"])
    return pd.DataFrame(rows)


def ingest(cfg: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run R0.1–R0.3 and return (clean accidents, quality table). Implements R0.1–R0.5."""
    ing = cfg["ingest"]
    raw = read_state_chunks(cfg["paths"]["raw_csv"], cfg["state"], ing["columns"], ing["chunksize"])
    n_raw = len(raw)
    timed, bad_time = parse_times(raw)
    bbox = cfg["state_bbox"]
    if bbox == "auto":
        bbox = auto_bbox(timed, float((cfg.get("state_auto") or {}).get("bbox_pad_deg", 0.5)))
        print(f"[ingest] bounding box derived from the data (A31): {bbox}", flush=True)
    located, coord_drops = clean_coords(timed, bbox)
    keys = ["lat" if k == "Start_Lat" else "lon" if k == "Start_Lng" else k for k in ing["duplicate_keys"]]
    dedup, dups = drop_duplicates(located, keys)
    clean = normalise_types(dedup)
    drops = {"state_rows_read": n_raw, "unparseable_time": bad_time, **coord_drops,
             "exact_duplicates": int(dups["count"].sum()) if len(dups) else 0, "rows_kept": len(clean)}
    return clean, quality_tables(clean, drops, dups)


def run(cfg: dict[str, Any]) -> pd.DataFrame:
    """Ingest, write the state parquet and the data-quality table. Implements R0.4, R0.5."""
    clean, quality = ingest(cfg)
    if not clean["ID"].is_unique:
        raise ValueError("Accident IDs are not unique after cleaning (R0.4)")
    interim = Path(cfg["paths"]["interim_dir"])
    interim.mkdir(parents=True, exist_ok=True)
    clean.to_parquet(interim / f"accidents_{cfg['state']}.parquet", index=False)
    tables = Path(cfg["paths"]["tables_dir"])
    tables.mkdir(parents=True, exist_ok=True)
    quality.to_csv(tables / "data_quality.csv", index=False)
    return clean


def load_accidents(cfg: dict[str, Any]) -> pd.DataFrame:
    """Read the cleaned state parquet written by :func:`run`. Implements R0.4."""
    return pd.read_parquet(Path(cfg["paths"]["interim_dir"]) / f"accidents_{cfg['state']}.parquet")
