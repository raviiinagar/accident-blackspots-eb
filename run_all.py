"""Run the whole pipeline from config.yaml: ingest → sites → model → EB → validation → outputs → deck → dashboard.

Usage:  python run_all.py [--config config.yaml] [--from-step sites]
Implements R8.3 (single entry point). Only this file and src/validate.py select validation years (R9.1).
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import pandas as pd

from src import dashboard, deck, eb, features, ingest, model, report, sites, validate
from src.config import load_config, year_range

STEPS = ["ingest", "sites", "model", "eb", "validate", "report", "deck", "dashboard"]


def _p(cfg: dict[str, Any], key: str, name: str) -> Path:
    """Path of an output file inside a configured folder. Implements R8.3."""
    folder = Path(cfg["paths"][key])
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


def step_ingest(cfg: dict[str, Any]) -> None:
    """R0: ingest and data-quality outputs. Implements R0.1–R0.5."""
    acc = ingest.run(cfg)
    report.plot_year_source(acc, _p(cfg, "figures_dir", "accidents_per_year_by_source.png"))


def fit_accidents(cfg: dict[str, Any]) -> pd.DataFrame:
    """Cleaned accidents restricted to the fit years. Implements R9.1 (constitution Art. 4.1)."""
    acc = ingest.load_accidents(cfg)
    return acc[acc["year"].isin(year_range(cfg["years"]["fit"]))].reset_index(drop=True)


def step_sites(cfg: dict[str, Any]) -> None:
    """R1: sites, mapping, summary, eps evidence and site maps. Implements R1.1–R1.6."""
    acc_f = fit_accidents(cfg)
    assigned, site_df, summary = sites.run(acc_f, cfg)
    site_df.to_parquet(_p(cfg, "processed_dir", "sites.parquet"), index=False)
    assigned[["ID", "site_id", "year", "severe"]].to_parquet(_p(cfg, "processed_dir", "accident_site_map.parquet"), index=False)
    summary.to_csv(_p(cfg, "tables_dir", "sites_summary.csv"), index=False)
    prep = sites.prepare(acc_f, cfg)
    cand = prep["any_flag"] & prep["road_class"].ne("freeway") & prep["road_key"].ne("")
    dist = sites.nn_unique_distances(prep.loc[cand, ["x", "y"]].to_numpy())
    report.plot_eps_choice(dist, cfg["sites"]["intersection"]["eps_m"], _p(cfg, "figures_dir", "eps_choice.png"))
    report.plot_sites_map(acc_f, site_df, _p(cfg, "figures_dir", "sites_map.png"))
    report.sites_folium(site_df, _p(cfg, "maps_dir", "sites.html"))


def _load_assigned(cfg: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sites and F accident → site mapping from disk. Implements R2.1."""
    site_df = pd.read_parquet(_p(cfg, "processed_dir", "sites.parquet"))
    mapping = pd.read_parquet(_p(cfg, "processed_dir", "accident_site_map.parquet"))
    return site_df, mapping


def step_model(cfg: dict[str, Any]) -> None:
    """R2: panel, Poisson/NB2, tests, predictions. Implements R2.1–R2.6."""
    site_df, mapping = _load_assigned(cfg)
    panel = features.run(mapping, site_df, cfg, year_range(cfg["years"]["fit"]))
    panel.to_parquet(_p(cfg, "processed_dir", "panel_fit.parquet"), index=False)
    res = model.run(panel, cfg)
    res["predictions"].to_parquet(_p(cfg, "processed_dir", "predictions.parquet"), index=False)
    res["fits"].to_csv(_p(cfg, "tables_dir", "model_fit.csv"), index=False)
    res["coefs"].to_csv(_p(cfg, "tables_dir", "model_coefficients.csv"), index=False)
    _p(cfg, "tables_dir", "model_choice.md").write_text(res["choice_text"], encoding="utf-8")
    report.plot_mean_variance(res["mean_variance"], _p(cfg, "figures_dir", "mean_variance.png"))


def step_eb(cfg: dict[str, Any]) -> None:
    """R3: EB ranking, severity sensitivity, rank flips. Implements R3.1–R3.4."""
    site_df, _ = _load_assigned(cfg)
    panel = pd.read_parquet(_p(cfg, "processed_dir", "panel_fit.parquet"))
    preds = pd.read_parquet(_p(cfg, "processed_dir", "predictions.parquet"))
    fits = pd.read_csv(_p(cfg, "tables_dir", "model_fit.csv"))
    res = eb.run(panel, preds, fits, site_df, cfg)
    res["ranking"].to_csv(_p(cfg, "tables_dir", "eb_ranking.csv"), index=False)
    res["sensitivity"].to_csv(_p(cfg, "tables_dir", "severity_sensitivity.csv"), index=False)
    res["flips"].to_csv(_p(cfg, "tables_dir", "rank_flips.csv"), index=False)
    _p(cfg, "tables_dir", "rank_flips.md").write_text(res["flips_text"], encoding="utf-8")
    top_int = res["ranking"][res["ranking"]["site_type"] == "intersection"].head(10)
    top_int.to_csv(_p(cfg, "tables_dir", "top10_intersections.csv"), index=False)


def step_validate(cfg: dict[str, Any]) -> None:
    """R4: validation on later years. Implements R4.1–R4.8."""
    acc = ingest.load_accidents(cfg)
    site_df, fit_map = _load_assigned(cfg)
    ranking = pd.read_csv(_p(cfg, "tables_dir", "eb_ranking.csv"))
    fits = pd.read_csv(_p(cfg, "tables_dir", "model_fit.csv"))
    res = validate.run(acc, site_df, ranking, fits, cfg, fit_map)
    res["drift"].to_csv(_p(cfg, "tables_dir", "location_drift.csv"), index=False)
    res["trend"].to_csv(_p(cfg, "tables_dir", "top50_yearly_trend.csv"), index=False)
    report.plot_trend_drift(res["trend"], res["drift"], _p(cfg, "figures_dir", "location_drift.png"))
    res["validation"].to_csv(_p(cfg, "tables_dir", "validation.csv"), index=False)
    res["bootstrap"].to_csv(_p(cfg, "tables_dir", "validation_bootstrap.csv"), index=False)
    res["tests"].to_csv(_p(cfg, "tables_dir", "validation_tests.csv"), index=False)
    res["coverage"].to_csv(_p(cfg, "tables_dir", "coverage_by_year_source.csv"), index=False)
    res["v_counts"].to_parquet(_p(cfg, "processed_dir", "v_counts.parquet"), index=False)
    res["v_assign"].to_parquet(_p(cfg, "processed_dir", "v_assign.parquet"), index=False)
    _p(cfg, "tables_dir", "validation_summary.md").write_text(res["summary"], encoding="utf-8")
    _p(cfg, "tables_dir", "validation_meta.json").write_text(
        json.dumps({"unassigned_share": res["unassigned_share"]}, indent=2), encoding="utf-8")
    report.plot_ranking_comparison(res["validation"], _p(cfg, "figures_dir", "ranking_comparison.png"))


def step_report(cfg: dict[str, Any]) -> None:
    """R6: top-50 maps and site sheets for the top sites. Implements R6.1, R6.3."""
    ranking = pd.read_csv(_p(cfg, "tables_dir", "eb_ranking.csv"))
    top = ranking.head(cfg["validation"]["top_n"])
    acc = ingest.load_accidents(cfg)
    fit_years = year_range(cfg["years"]["fit"])
    v_years = year_range(cfg["years"]["validate"])
    acc_f = acc[acc["year"].isin(fit_years)]
    report.top50_folium(top, _p(cfg, "maps_dir", "top50.html"))
    report.plot_top50_map(acc_f, top, _p(cfg, "figures_dir", "top50_map.png"))
    _, mapping = _load_assigned(cfg)
    v_assign = pd.read_parquet(_p(cfg, "processed_dir", "v_assign.parquet"))
    links = pd.concat([mapping[["ID", "site_id"]], v_assign[["ID", "site_id"]]])
    acc_linked = acc.merge(links, on="ID", how="inner")
    radius_deg = cfg["report"]["sheet_radius_m"] / 111_000
    for _, site in top.head(cfg["report"]["site_sheets_top_k"]).iterrows():
        acc_site = acc_linked[acc_linked["site_id"] == site["site_id"]]
        near = acc[(acc["year"].isin(fit_years + v_years)) & ((acc["lat"] - site["lat"]).abs() < radius_deg)
                   & ((acc["lon"] - site["lon"]).abs() < radius_deg / 0.79)]
        report.site_sheet(site, acc_site, near, fit_years, v_years, cfg,
                          _p(cfg, "site_sheets_dir", f"site_{int(site['rank']):02d}_{site['site_id']}.pdf"))


def step_deck(cfg: dict[str, Any]) -> None:
    """R8.4: build the slide deck from outputs. Implements R8.4."""
    deck.build(cfg)


def step_dashboard(cfg: dict[str, Any]) -> None:
    """R6.4: single-page results dashboard outputs/index.html. Implements R6.4."""
    path = dashboard.build(cfg, year_range(cfg["years"]["validate"]))
    print(f"Open the results dashboard: {path}", flush=True)


def main(config: str | None = None, from_step: str = "ingest") -> None:
    """Run the steps from ``from_step`` onwards. Implements R8.3."""
    cfg = load_config(config)
    funcs = {"ingest": step_ingest, "sites": step_sites, "model": step_model, "eb": step_eb,
             "validate": step_validate, "report": step_report, "deck": step_deck,
             "dashboard": step_dashboard}
    for name in STEPS[STEPS.index(from_step):]:
        t = time.time()
        funcs[name](cfg)
        print(f"[{name}] done in {time.time() - t:.1f}s", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=None)
    ap.add_argument("--from-step", default="ingest", choices=STEPS)
    args = ap.parse_args()
    main(args.config, args.from_step)
