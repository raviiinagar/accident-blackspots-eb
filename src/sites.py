"""Site definition: projection, road keys, road classes, intersection clusters, grid segments.

Implements R1.1–R1.6 and the exposure proxies of R5.1 (road class, county group).
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd
from pyproj import Transformer
from sklearn.cluster import DBSCAN
from sklearn.neighbors import NearestNeighbors

from src.config import require_years, year_range

DIRECTION = re.compile(r"\s+(N|S|E|W|NB|SB|EB|WB|NORTHBOUND|SOUTHBOUND|EASTBOUND|WESTBOUND)$")
INTERSTATE = re.compile(r"^(INTERSTATE|I)[\s-]*(\d+)")
CLASS_ORDER = {"local": 0, "arterial": 1, "freeway": 2}


# ---------------------------------------------------------------- projection (R1.1)
def project(lon: np.ndarray, lat: np.ndarray, src: str, dst: str) -> tuple[np.ndarray, np.ndarray]:
    """Project lon/lat arrays from ``src`` to the metric CRS ``dst``. Implements R1.1."""
    tr = Transformer.from_crs(src, dst, always_xy=True)
    x, y = tr.transform(np.asarray(lon, dtype=float), np.asarray(lat, dtype=float))
    return np.asarray(x), np.asarray(y)


def unproject(x: np.ndarray, y: np.ndarray, src: str, dst: str) -> tuple[np.ndarray, np.ndarray]:
    """Convert metric x/y in ``src`` back to lon/lat in ``dst``. Implements R1.1."""
    tr = Transformer.from_crs(src, dst, always_xy=True)
    lon, lat = tr.transform(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
    return np.asarray(lon), np.asarray(lat)


# ---------------------------------------------------------------- roads (R1.3, A12)
def road_key(street: pd.Series) -> pd.Series:
    """Normalise street names to a direction-free road key, e.g. ``"I-95 N"`` → ``"I-95"``. Implements R1.3 AC2."""
    s = street.fillna("").astype(str).str.upper().str.strip()
    s = s.str.replace(r"\s+", " ", regex=True)
    s = s.str.replace(INTERSTATE, lambda m: f"I-{m.group(2)}", regex=True)
    s = s.str.replace(DIRECTION, "", regex=True)
    return s.str.strip()


def road_class(keys: pd.Series, patterns: dict[str, str]) -> pd.Series:
    """Classify road keys as freeway / arterial / local by config regexes. Implements R5.1, A12."""
    out = pd.Series("local", index=keys.index, dtype="object")
    is_art = keys.str.contains(patterns["arterial"], regex=True, na=False)
    is_fwy = keys.str.contains(patterns["freeway"], regex=True, na=False)
    out[is_art] = "arterial"
    out[is_fwy] = "freeway"  # freeway wins over arterial
    return out


# ---------------------------------------------------------------- intersections (R1.2)
def nn_unique_distances(xy: np.ndarray) -> np.ndarray:
    """Nearest-neighbour distance (m) between unique locations; the evidence for eps. Implements R1.2 AC2."""
    uniq = np.unique(np.round(xy, 1), axis=0)
    if len(uniq) < 2:
        return np.array([])
    dist, _ = NearestNeighbors(n_neighbors=2).fit(uniq).kneighbors(uniq)
    return dist[:, 1]


def cluster_points(xy: np.ndarray, eps: float, min_samples: int) -> np.ndarray:
    """DBSCAN labels for metric points (input order must be deterministic). Implements R1.2 AC1."""
    if len(xy) == 0:
        return np.array([], dtype=int)
    return DBSCAN(eps=eps, min_samples=min_samples).fit_predict(xy)


def nearest_within(points: np.ndarray, centres: np.ndarray, radius: float) -> np.ndarray:
    """Index of the nearest centre within ``radius`` for each point, or -1. Implements R1.4 AC2."""
    if len(points) == 0 or len(centres) == 0:
        return np.full(len(points), -1, dtype=int)
    dist, idx = NearestNeighbors(n_neighbors=1).fit(centres).kneighbors(points)
    return np.where(dist[:, 0] <= radius, idx[:, 0], -1)


def cell_index(x: np.ndarray, y: np.ndarray, cell_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Grid cell indices of metric coordinates. Implements R1.3 AC1, A20."""
    return np.floor(np.asarray(x) / cell_m).astype(int), np.floor(np.asarray(y) / cell_m).astype(int)


# ---------------------------------------------------------------- preparation
def prepare(acc: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Add metric coordinates, road key, road class, grid cell and flag columns. Implements R1.1, R1.3, R5.1."""
    out = acc.copy()
    out["x"], out["y"] = project(out["lon"].to_numpy(), out["lat"].to_numpy(),
                                 cfg["crs"]["geographic"], cfg["crs"]["metric"])
    out["road_key"] = road_key(out["Street"])
    out["road_class"] = road_class(out["road_key"], cfg["roads"])
    out["cell_x"], out["cell_y"] = cell_index(out["x"], out["y"], cfg["sites"]["segment"]["cell_m"])
    flags = cfg["sites"]["intersection"]["flags"]
    out["any_flag"] = out[flags].any(axis=1)
    out["severe"] = out["Severity"] >= cfg["severity"]["severe_level"]
    return out


# ---------------------------------------------------------------- assignment of F accidents
def assign_fit_accidents(acc: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Assign every F accident to one site and return it with a ``site_id`` column.

    Rules (design §4): freeway → segment; flagged non-freeway → DBSCAN intersection; unflagged
    non-freeway within snap radius of an intersection centroid → that intersection; rest → segment
    (road key × grid cell); no street → unassigned. Implements R1.2–R1.4.
    """
    require_years(acc, year_range(cfg["years"]["fit"]), "site building")
    p = prepare(acc, cfg)
    icfg = cfg["sites"]["intersection"]
    has_key = p["road_key"].ne("")
    cand = p["any_flag"] & p["road_class"].ne("freeway") & has_key

    c = p[cand].sort_values(["x", "y", "ID"])
    labels = cluster_points(c[["x", "y"]].to_numpy(), icfg["eps_m"], icfg["min_samples"])
    site = pd.Series(pd.NA, index=p.index, dtype="object")
    site.loc[c.index] = [f"INT-{lab + 1:05d}" for lab in labels]

    centres = (pd.DataFrame({"site_id": site.loc[c.index], "x": c["x"], "y": c["y"]})
               .groupby("site_id")[["x", "y"]].mean().sort_index())
    snap = ~cand & has_key & p["road_class"].ne("freeway")
    hit = nearest_within(p.loc[snap, ["x", "y"]].to_numpy(), centres.to_numpy(), icfg["snap_radius_m"])
    snapped = p.loc[snap].index[hit >= 0]
    site.loc[snapped] = centres.index.to_numpy()[hit[hit >= 0]]

    seg = site.isna() & has_key
    seg_keys = p.loc[seg, ["road_key", "cell_x", "cell_y"]]
    uniq = seg_keys.drop_duplicates().sort_values(["road_key", "cell_x", "cell_y"]).reset_index(drop=True)
    uniq["site_id"] = [f"SEG-{i + 1:05d}" for i in range(len(uniq))]
    site.loc[seg] = seg_keys.merge(uniq, on=["road_key", "cell_x", "cell_y"], how="left")["site_id"].to_numpy()

    p["site_id"] = site
    return p


def _mode(df: pd.DataFrame, col: str) -> pd.Series:
    """Most frequent value of ``col`` per site (ties → alphabetical). Implements R1.5 AC1."""
    counts = df.groupby(["site_id", col], dropna=True).size().rename("n").reset_index()
    counts = counts.sort_values(["site_id", "n", col], ascending=[True, False, True])
    return counts.drop_duplicates("site_id").set_index("site_id")[col]


def county_groups(sites: pd.DataFrame, min_sites: int) -> pd.Series:
    """Pool counties with fewer than ``min_sites`` sites of the same type into ``OTHER``. Implements R5.1, A21."""
    size = sites.groupby(["site_type", "county"])["site_id"].transform("size")
    return sites["county"].where(size >= min_sites, "OTHER")


def site_table(assigned: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Build one row per site with attributes computed from F accidents only. Implements R1.5."""
    a = assigned[assigned["site_id"].notna()].copy()
    a["class_rank"] = a["road_class"].map(CLASS_ORDER)
    a["street_clean"] = a["Street"].astype(str).str.strip()
    g = a.groupby("site_id")
    s = pd.DataFrame({
        "x": g["x"].mean(), "y": g["y"].mean(),
        "n_fit": g.size(), "n_fit_severe": g["severe"].sum(),
        "signal": g["Traffic_Signal"].mean() > 0.5, "stop": g["Stop"].mean() > 0.5,
        "crossing": g["Crossing"].mean() > 0.5,
        "class_rank": g["class_rank"].max(),
        "diam_m": np.hypot(g["x"].max() - g["x"].min(), g["y"].max() - g["y"].min()),
    })
    s["site_type"] = np.where(s.index.str.startswith("INT"), "intersection", "segment")
    s["road_class"] = s["class_rank"].map({v: k for k, v in CLASS_ORDER.items()})
    s["road_key"] = _mode(a, "road_key")
    s["street"] = _mode(a, "street_clean")
    s["county"] = _mode(a, "County").fillna("UNKNOWN")
    cells = g[["cell_x", "cell_y"]].first()
    is_seg = s["site_type"].eq("segment").to_numpy()
    for col in ["cell_x", "cell_y"]:
        s[col] = np.where(is_seg, cells[col].to_numpy(), -1).astype(int)
    s.loc[s["site_type"].eq("segment"), "diam_m"] = np.nan
    s["lon"], s["lat"] = unproject(s["x"].to_numpy(), s["y"].to_numpy(), cfg["crs"]["metric"], cfg["crs"]["geographic"])
    s = s.drop(columns="class_rank").reset_index().rename(columns={"index": "site_id"})
    s["county_group"] = county_groups(s, cfg["model"]["min_sites_per_county"])
    cols = ["site_id", "site_type", "road_key", "street", "road_class", "signal", "stop", "crossing",
            "county", "county_group", "x", "y", "lat", "lon", "cell_x", "cell_y", "diam_m",
            "n_fit", "n_fit_severe"]
    return s[cols].sort_values("site_id").reset_index(drop=True)


def summary_table(assigned: pd.DataFrame, sites: pd.DataFrame) -> pd.DataFrame:
    """Site counts, accidents-per-site distribution, single-accident share, assignment rate, diameters. Implements R1.6 AC2, R1.2 AC3."""
    rows: list[dict[str, Any]] = []
    for (t, c), n in sites.groupby(["site_type", "road_class"]).size().items():
        rows.append({"metric": "sites", "group": f"{t}/{c}", "value": int(n)})
    for t, grp in sites.groupby("site_type"):
        q = grp["n_fit"].quantile([0, .25, .5, .75, .9, .99, 1.0])
        for k, v in q.items():
            rows.append({"metric": f"accidents_per_site_q{int(k * 100)}", "group": t, "value": float(v)})
        rows.append({"metric": "share_sites_single_accident", "group": t, "value": float((grp["n_fit"] == 1).mean())})
        rows.append({"metric": "fit_accidents", "group": t, "value": int(grp["n_fit"].sum())})
    inter = sites[sites["site_type"] == "intersection"]["diam_m"]
    for name, v in [("median", inter.median()), ("p99", inter.quantile(.99)), ("max", inter.max())]:
        rows.append({"metric": f"intersection_diameter_m_{name}", "group": "intersection", "value": float(v)})
    rows.append({"metric": "share_fit_accidents_assigned", "group": "all", "value": float(assigned["site_id"].notna().mean())})
    rows.append({"metric": "fit_accidents_unassigned_no_street", "group": "all", "value": int(assigned["site_id"].isna().sum())})
    rows.append({"metric": "sites_total", "group": "all", "value": int(len(sites))})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- frozen assignment (used by R4.1)
def assign_to_frozen_sites(acc: pd.DataFrame, sites: pd.DataFrame, cfg: dict[str, Any]) -> pd.Series:
    """Assign accidents (any period) to existing sites without changing them. Implements R4.1 AC2, A26.

    Non-freeway accidents within the snap radius of an intersection centroid → that intersection;
    otherwise the segment with the same (road key, cell) if it exists; else unassigned (NA).
    """
    p = prepare(acc, cfg)
    out = pd.Series(pd.NA, index=p.index, dtype="object")
    inter = sites[sites["site_type"] == "intersection"].sort_values("site_id")
    cand = p["road_class"].ne("freeway") & p["road_key"].ne("")
    hit = nearest_within(p.loc[cand, ["x", "y"]].to_numpy(), inter[["x", "y"]].to_numpy(),
                         cfg["sites"]["intersection"]["snap_radius_m"])
    idx = p.loc[cand].index[hit >= 0]
    out.loc[idx] = inter["site_id"].to_numpy()[hit[hit >= 0]]
    seg = sites[sites["site_type"] == "segment"][["road_key", "cell_x", "cell_y", "site_id"]]
    rest = out.isna() & p["road_key"].ne("")
    merged = p.loc[rest, ["road_key", "cell_x", "cell_y"]].merge(seg, on=["road_key", "cell_x", "cell_y"], how="left")
    out.loc[rest] = merged["site_id"].to_numpy()
    return out


def run(acc_fit: pd.DataFrame, cfg: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build sites from F accidents; return (assigned accidents, sites, summary). Implements R1.2–R1.6."""
    assigned = assign_fit_accidents(acc_fit, cfg)
    sites = site_table(assigned, cfg)
    return assigned, sites, summary_table(assigned, sites)
