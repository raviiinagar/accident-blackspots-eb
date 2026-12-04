"""Site-year panel for the count models. Implements R2.1 and R2.2."""
from __future__ import annotations

from typing import Any

import pandas as pd

from src.config import require_years

MODEL_ATTRS = ["site_type", "road_class", "signal", "stop", "crossing", "county_group"]


def build_panel(assigned: pd.DataFrame, sites: pd.DataFrame, years: list[int]) -> pd.DataFrame:
    """One row per site × year in ``years`` with ``n_all`` and ``n_severe``, zeros included. Implements R2.1."""
    a = assigned[assigned["site_id"].notna()]
    require_years(a, years, "panel building")
    grid = pd.MultiIndex.from_product([sites["site_id"].sort_values(), years], names=["site_id", "year"])
    counts = a.groupby(["site_id", "year"]).agg(n_all=("ID", "size"), n_severe=("severe", "sum"))
    panel = counts.reindex(grid, fill_value=0).reset_index()
    panel[["n_all", "n_severe"]] = panel[["n_all", "n_severe"]].astype(int)
    attrs = sites[["site_id"] + MODEL_ATTRS].copy()
    for col in ["signal", "stop", "crossing"]:
        attrs[col] = attrs[col].astype(int)
    return panel.merge(attrs, on="site_id", how="left")


def model_frame(panel: pd.DataFrame, site_type: str) -> pd.DataFrame:
    """Rows of one site type, ready for a patsy formula. Implements R2.2 AC1."""
    df = panel[panel["site_type"] == site_type].copy()
    df["year"] = df["year"].astype(str)
    return df.reset_index(drop=True)


def run(assigned: pd.DataFrame, sites: pd.DataFrame, cfg: dict[str, Any], years: list[int]) -> pd.DataFrame:
    """Build the fit panel and check its shape. Implements R2.1 AC2."""
    panel = build_panel(assigned, sites, years)
    if len(panel) != len(sites) * len(years):
        raise AssertionError("panel rows != sites × years (R2.1 AC2)")
    return panel
