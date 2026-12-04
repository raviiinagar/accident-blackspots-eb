"""Configuration loading and the leakage guard.

Implements R9.2 (single config, seeds) and R9.1 (leakage guard).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load ``config.yaml`` into a dict. Implements R9.2.

    Relative paths in ``paths`` are resolved against the folder that holds the config file,
    so the pipeline can run from any working directory (and on a temp copy in tests, R8.3).
    """
    cfg_path = Path(path) if path else ROOT / "config.yaml"
    with open(cfg_path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    base = cfg_path.resolve().parent
    cfg["paths"] = {k: str((base / v).resolve()) for k, v in cfg["paths"].items()}
    cfg["_root"] = str(base)
    return resolve_state(cfg)


# Two-letter codes used by the dataset's State column, for slide and page titles (A31).
STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


def resolve_state(cfg: dict[str, Any]) -> dict[str, Any]:
    """Fill the state-specific settings from ``state_profiles`` or the ``state_auto`` rules. Implements R9.2, A31.

    Sets ``state_name``, ``traffic_counts``, ``state_bbox`` (a dict, or ``"auto"`` for ingest to derive
    from the data) and ``crs.metric``. A config that already sets ``state_bbox`` keeps it.
    """
    code = str(cfg["state"]).upper()
    cfg["state"] = code
    prof = (cfg.get("state_profiles") or {}).get(code, {})
    auto = cfg.get("state_auto") or {}
    cfg["state_name"] = prof.get("name", STATE_NAMES.get(code, code))
    cfg["traffic_counts"] = prof.get("traffic_counts", auto.get("traffic_counts", "state DOT AADT counts"))
    cfg.setdefault("state_bbox", prof.get("bbox", "auto"))
    if cfg["crs"].get("metric", "auto") == "auto":
        cfg["crs"]["metric"] = prof.get("metric_crs", auto.get("metric_crs", "EPSG:5070"))
    return cfg


def year_range(bounds: list[int]) -> list[int]:
    """Expand an inclusive ``[start, end]`` pair into a list of years. Implements R9.2."""
    start, end = int(bounds[0]), int(bounds[1])
    return list(range(start, end + 1))


def require_years(df: pd.DataFrame, allowed: list[int], step: str) -> None:
    """Raise if ``df`` holds any row whose ``year`` is not in ``allowed``.

    This is the leakage guard called at the entry of site building, model fitting, EB and
    ranking. Implements R9.1 AC1 (constitution Art. 4).
    """
    if "year" not in df.columns:
        raise KeyError(f"{step}: input has no 'year' column; cannot check for leakage")
    bad = ~df["year"].isin(allowed)
    if bad.any():
        found = sorted(df.loc[bad, "year"].unique().tolist())
        raise ValueError(f"LEAKAGE in {step}: years {found} outside allowed {allowed}")
