"""Synthetic US-Accidents-like CSV for unit and smoke tests (no real data needed). Supports R8.3 AC2."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["ID", "Source", "Severity", "Start_Time", "Start_Lat", "Start_Lng", "Street", "City", "County",
           "State", "Junction", "Traffic_Signal", "Stop", "Crossing", "Roundabout", "Give_Way", "Railway",
           "Weather_Condition", "Sunrise_Sunset"]


def make_accidents(n_target: int = 10_000, seed: int = 0) -> pd.DataFrame:
    """Accidents on a toy road network near Richmond VA, 2016–2022, with site-level over-dispersion. Supports R8.3."""
    rng = np.random.default_rng(seed)
    locs = []
    for i in range(80):  # junctions on local/arterial grid
        locs.append(("Broad St" if i % 2 else f"Oak {i} Rd", 37.50 + 0.004 * (i % 20), -77.50 + 0.006 * (i // 20),
                     True, "Henrico" if i < 40 else "Richmond City"))
    for i in range(150):  # freeway points along I-95
        locs.append(("I-95 N" if i % 2 else "I-95 S", 37.40 + 0.003 * i, -77.43, False, "Henrico" if i < 75 else "Hanover"))
    for i in range(150):  # local mid-block points
        locs.append((f"Elm {i % 15} St", 37.55 + 0.002 * i, -77.60 + 0.001 * (i % 7), False,
                     "Henrico" if i < 75 else "Richmond City"))
    risk = rng.gamma(shape=0.8, scale=1.0, size=len(locs))
    risk = risk / risk.sum() * n_target
    rows = []
    for (street, lat, lon, junction, county), lam in zip(locs, risk):
        n = rng.poisson(lam)
        for _ in range(n):
            year = int(rng.choice([2016, 2017, 2018, 2019, 2020, 2021, 2022]))
            ts = pd.Timestamp(year=year, month=int(rng.integers(1, 13)), day=int(rng.integers(1, 28)),
                              hour=int(rng.integers(0, 24)), minute=int(rng.integers(0, 60)))
            fmt = "%Y-%m-%d %H:%M:%S" if rng.random() < 0.7 else "%Y-%m-%d %H:%M:%S.000000000"
            rows.append({"Source": "Source2" if (year < 2020) == (rng.random() < 0.8) else "Source1",
                         "Severity": int(rng.choice([1, 2, 3, 4], p=[0.02, 0.6, 0.3, 0.08])),
                         "Start_Time": ts.strftime(fmt),
                         "Start_Lat": lat + rng.normal(0, 0.00008), "Start_Lng": lon + rng.normal(0, 0.00008),
                         "Street": street, "City": "Richmond", "County": county, "State": "VA",
                         "Junction": junction and rng.random() < 0.6, "Traffic_Signal": junction and rng.random() < 0.7,
                         "Stop": False, "Crossing": junction and rng.random() < 0.3, "Roundabout": False,
                         "Give_Way": False, "Railway": False,
                         "Weather_Condition": str(rng.choice(["Clear", "Fair", "Light Rain", "Cloudy"])),
                         "Sunrise_Sunset": str(rng.choice(["Day", "Night"], p=[0.7, 0.3]))})
    df = pd.DataFrame(rows)
    other = df.sample(200, random_state=seed).assign(State="MD", Start_Lat=39.0, Start_Lng=-76.6)
    dup = df.sample(50, random_state=seed + 1)
    df = pd.concat([df, other, dup], ignore_index=True)
    df["ID"] = [f"A-{i}" for i in range(len(df))]
    return df[COLUMNS]


def write_csv(path: Path, n_target: int = 10_000, seed: int = 0) -> Path:
    """Write the synthetic CSV and return its path. Supports R8.3 AC2."""
    path.parent.mkdir(parents=True, exist_ok=True)
    make_accidents(n_target, seed).to_csv(path, index=False)
    return path
