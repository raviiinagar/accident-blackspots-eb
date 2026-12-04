"""Unit tests for ingest, sites, features, model, EB and validation helpers (R0–R4, R9)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from pyproj import Geod

from src import eb, features, ingest, model, sites, validate
from src.config import load_config, require_years
from tests.synthetic import make_accidents


@pytest.fixture(scope="module")
def cfg():
    return load_config()


# ---------------------------------------------------------------- config (R9.2, R9.1)
def test_config_has_all_sections(cfg):
    for key in ["state", "years", "paths", "sites", "severity", "model", "validation", "roads"]:
        assert key in cfg
    assert cfg["state"] == "VA"


def test_require_years_raises_on_leak():
    with pytest.raises(ValueError, match="LEAKAGE"):
        require_years(pd.DataFrame({"year": [2018, 2020]}), [2016, 2017, 2018, 2019], "test")


# ---------------------------------------------------------------- ingest (R0)
def test_state_filter_and_missing_file(tmp_path, cfg):
    df = make_accidents(500)
    p = tmp_path / "raw.csv"
    df.to_csv(p, index=False)
    out = ingest.read_state_chunks(p, "VA", cfg["ingest"]["columns"], 100)
    assert set(out["State"]) == {"VA"} and len(out) == (df["State"] == "VA").sum()
    with pytest.raises(FileNotFoundError, match="kaggle datasets download"):
        ingest.read_state_chunks(tmp_path / "nope.csv", "VA", cfg["ingest"]["columns"], 100)


def test_mixed_time_parsing():
    df = pd.DataFrame({"Start_Time": ["2016-02-08 05:46:00", "2019-06-12 10:10:56.000000000", "garbage"]})
    out, bad = ingest.parse_times(df)
    assert out["year"].tolist() == [2016, 2019] and bad == 1


def test_coords_and_dedup(cfg):
    df = pd.DataFrame({"Start_Lat": [37.5, np.nan, 45.0, 37.5], "Start_Lng": [-77.4, -77.4, -77.4, -77.4],
                       "Start_Time": ["t"] * 4, "Street": ["A"] * 4, "year": [2018] * 4, "Source": ["S"] * 4})
    kept, counts = ingest.clean_coords(df, cfg["state_bbox"])
    assert counts == {"missing_coordinates": 1, "outside_bbox": 1} and len(kept) == 2
    dedup, rep = ingest.drop_duplicates(kept, ["Start_Time", "lat", "lon", "Street"])
    assert len(dedup) == 1 and rep["count"].sum() == 1


# ---------------------------------------------------------------- sites (R1)
def test_projection_100m(cfg):
    lon2, lat2, _ = Geod(ellps="GRS80").fwd(-77.4, 37.5, 45, 100)
    x, y = sites.project(np.array([-77.4, lon2]), np.array([37.5, lat2]), cfg["crs"]["geographic"], cfg["crs"]["metric"])
    assert abs(np.hypot(x[1] - x[0], y[1] - y[0]) - 100) < 1


def test_road_key_and_class(cfg):
    keys = sites.road_key(pd.Series(["I-95 N", "I-95 S", " I-95", "Interstate 95", "Jefferson Davis Hwy", " Jefferson Davis Hwy"]))
    assert keys.tolist()[:4] == ["I-95"] * 4 and keys.iat[4] == keys.iat[5]
    cls = sites.road_class(pd.Series(["I-95", "CAPITAL BELTWAY", "JEFFERSON DAVIS HWY", "US-1", "MAIN ST"]), cfg["roads"])
    assert cls.tolist() == ["freeway", "freeway", "arterial", "arterial", "local"]


def test_dbscan_30m_joins_300m_separates():
    xy = np.array([[0, 0], [30, 0], [330, 0]], dtype=float)
    lab = sites.cluster_points(xy, eps=50, min_samples=1)
    assert lab[0] == lab[1] and lab[2] != lab[0]


def _fit_acc(cfg, n=3000):
    acc, _ = ingest.parse_times(make_accidents(n).query("State == 'VA'"))
    acc, _ = ingest.clean_coords(acc, cfg["state_bbox"])
    acc = ingest.normalise_types(acc)
    return acc[acc["year"].between(2016, 2019)].reset_index(drop=True)


def test_each_accident_one_site(cfg):
    acc = _fit_acc(cfg)
    assigned, site_df, _ = sites.run(acc, cfg)
    assert assigned["ID"].is_unique and assigned["site_id"].notna().all()
    assert set(assigned["site_id"]) == set(site_df["site_id"])
    fwy = assigned["road_class"].eq("freeway")
    assert assigned.loc[fwy, "site_id"].str.startswith("SEG").all()


def test_frozen_assignment_matches_fit(cfg):
    acc = _fit_acc(cfg)
    assigned, site_df, _ = sites.run(acc, cfg)
    again = sites.assign_to_frozen_sites(acc, site_df, cfg)
    assert (again == assigned["site_id"]).mean() > 0.95


# ---------------------------------------------------------------- features (R2.1)
def test_panel_shape_and_sums(cfg):
    acc = _fit_acc(cfg)
    assigned, site_df, _ = sites.run(acc, cfg)
    panel = features.build_panel(assigned, site_df, [2016, 2017, 2018, 2019])
    assert len(panel) == len(site_df) * 4
    assert panel["n_all"].sum() == assigned["site_id"].notna().sum()
    assert (panel["n_all"] == 0).any()


# ---------------------------------------------------------------- model (R2)
def _synthetic_panel(alpha: float, n_sites: int = 1500, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    cls = rng.choice(["local", "arterial"], n_sites)
    base = np.where(cls == "arterial", 2.0, 0.8)
    eff = rng.gamma(1 / alpha, alpha, n_sites) if alpha > 0 else np.ones(n_sites)
    rows = [{"site_id": f"S{i}", "year": str(y), "n_all": rng.poisson(base[i] * eff[i]), "road_class": cls[i],
             "signal": 0, "stop": 0, "crossing": 0, "county_group": "X"} for i in range(n_sites) for y in range(2016, 2020)]
    return pd.DataFrame(rows)


def test_model_chooses_nb_on_overdispersed_and_poisson_on_poisson(cfg):
    for alpha, expected in [(1.0, "nb2"), (0.0, "poisson")]:
        df = _synthetic_panel(alpha)
        df["n_severe"] = df["n_all"]
        res = model.fit_one(df, "segment", "all", cfg)
        assert res["fit"]["chosen"] == expected
        if expected == "nb2":
            assert 0.7 < res["fit"]["nb2_alpha"] < 1.3


def test_poisson_sum_mu_equals_sum_y(cfg):
    df = _synthetic_panel(1.0)
    pois = model.fit_poisson(df, model.build_formula(df, "n_all"))
    assert abs(pois.predict(df).sum() / df["n_all"].sum() - 1) < 0.01


def test_lr_boundary_correction():
    lr, p = model.lr_test_alpha(-100.0, -101.0)
    assert lr == 2.0 and abs(p - 0.5 * 0.1572992) < 1e-4


# ---------------------------------------------------------------- EB (R3)
def test_eb_hand_example():
    w, neb, exc = eb.eb_estimate(np.array([4.0]), np.array([10.0]), 0.5)
    assert np.allclose([w[0], neb[0], exc[0]], [1 / 3, 8.0, 4.0])


def test_eb_poisson_alpha_zero():
    w, neb, exc = eb.eb_estimate(np.array([4.0]), np.array([10.0]), 0.0)
    assert w[0] == 1 and neb[0] == 4 and exc[0] == 0


def test_weighted_excess_and_rank_ties():
    assert eb.weighted_excess(np.array([2.0]), np.array([1.0]), 3)[0] == 4.0
    df = pd.DataFrame({"site_id": ["B", "A", "C"], "s": [1.0, 1.0, 5.0]})
    assert eb.rank_desc(df, "s").tolist() == [3, 2, 1]


# ---------------------------------------------------------------- validation (R4)
def test_consistency_tests_toy():
    rf = pd.Series([1, 2, 3, 4])
    rv = pd.Series([2, 1, 4, 3])
    n = pd.Series([10, 5, 1, 0])
    out = validate.consistency_tests(rf, rv, n, top_n=2)
    assert out == {"SCT_v_accidents": 15.0, "MCT_overlap": 2, "TRDT": 2.0}


def test_bootstrap_deterministic():
    ranks = np.column_stack([np.arange(1, 101), np.arange(100, 0, -1)])
    vals = np.arange(100, dtype=float)[:, None]
    a = validate.bootstrap(ranks, vals, 10, 50, 42)
    b = validate.bootstrap(ranks, vals, 10, 50, 42)
    assert np.array_equal(a, b) and a.shape == (50, 2, 1)
