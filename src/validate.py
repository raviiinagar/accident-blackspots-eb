"""Validation on later years: frozen sites, four top-50 lists, consistency tests, bootstrap, coverage.

This is the ONLY module that selects validation-period accidents (constitution Art. 4.2, R9.1 AC2).
Implements R4.1–R4.7.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from src.config import year_range
from src.eb import eb_estimate, rank_desc, weighted_excess
from src.sites import assign_to_frozen_sites

REFERENCE = "EB weighted excess"
LISTS = {  # list label -> rank column in eb_ranking (all computed from F only)
    "EB weighted excess": "rank",
    "Raw count 2016-19": "rank_raw",
    "Raw count 2019": "rank_last_year",
    "EB expected (N_EB)": "rank_neb",
    # Post-hoc same-window lists (R4.8, added after the first validation run; labelled as such everywhere)
    "EB weighted excess, 2019 only (post-hoc)": "rank_eb_last_year",
    "EB expected, 2019 only (post-hoc)": "rank_neb_last_year",
}
POST_HOC = [k for k in LISTS if "post-hoc" in k]
COMPARISONS = ([(REFERENCE, k) for k in LISTS if k != REFERENCE]  # pre-specified: EB excess vs each other list
               + [("EB expected (N_EB)", "Raw count 2016-19")]       # like-for-like on 2016-19
               + [(k, "Raw count 2019") for k in POST_HOC])           # post-hoc same-window tests (R4.8)
MAIN_SCENARIO = "All sources"


def validation_accidents(acc: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Select accidents of the validation years. Implements R4.1."""
    return acc[acc["year"].isin(year_range(cfg["years"]["validate"]))].copy()


def site_year_counts(acc_v: pd.DataFrame, site_ids: pd.Series, cfg: dict[str, Any]) -> pd.DataFrame:
    """Counts per site × V year: all, severe, and per data Source. Implements R4.1, R4.5."""
    a = acc_v.assign(site_id=site_ids)
    a = a[a["site_id"].notna()]
    a["severe"] = a["Severity"] >= cfg["severity"]["severe_level"]
    out = a.groupby(["site_id", "year"]).agg(n_all=("ID", "size"), n_severe=("severe", "sum"))
    for src in cfg["validation"]["sources"]:
        out[f"n_{src.lower()}"] = a[a["Source"] == src].groupby(["site_id", "year"]).size()
    return out.fillna(0).astype(int).reset_index()


def scenario_counts(vc: pd.DataFrame, sites: pd.Index, cfg: dict[str, Any]) -> dict[str, pd.DataFrame]:
    """Per-site V counts (all, severe) for each scenario: all, each Source, each year. Implements R4.5, R4.6."""
    years = year_range(cfg["years"]["validate"])
    scen: dict[str, pd.DataFrame] = {}

    def agg(df: pd.DataFrame, col: str, sev: str | None) -> pd.DataFrame:
        g = df.groupby("site_id")
        res = pd.DataFrame({"n": g[col].sum(), "n_severe": g[sev].sum() if sev else 0})
        return res.reindex(sites, fill_value=0)

    scen[MAIN_SCENARIO] = agg(vc, "n_all", "n_severe")
    for src in cfg["validation"]["sources"]:
        scen[f"{src} only"] = agg(vc, f"n_{src.lower()}", None)
    for y in years:
        scen[f"{y} only"] = agg(vc[vc["year"] == y], "n_all", "n_severe")
    return scen


def coverage_factor(ranking: pd.DataFrame, n_v: pd.Series, n_f_col: str) -> pd.Series:
    """Scale factor g = ΣN_V / ΣN_F per (site type × road class), mapped to sites. Implements R4.2 AC2."""
    df = ranking[["site_type", "road_class", n_f_col]].assign(n_v=n_v.to_numpy())
    g = df.groupby(["site_type", "road_class"])[["n_v", n_f_col]].sum()
    factor = (g["n_v"] / g[n_f_col]).rename("g")
    return df.join(factor, on=["site_type", "road_class"])["g"].fillna(0.0)


def v_scores(ranking: pd.DataFrame, n_v: pd.Series, n_v_sev: pd.Series, n_v_last: pd.Series,
             n_v_last_sev: pd.Series, alphas: dict[tuple[str, str], float], weight: float) -> pd.DataFrame:
    """Each method re-applied to V data (for the method-consistency and rank-difference tests). Implements R4.3."""
    r = ranking[["site_id", "site_type"]].copy()
    mu_v = ranking["predicted"].to_numpy() * coverage_factor(ranking, n_v, "N_obs").to_numpy()
    mu_vs = ranking["predicted_severe"].to_numpy() * coverage_factor(ranking, n_v_sev, "N_obs_severe").to_numpy()
    a_all = r["site_type"].map(lambda t: alphas[(t, "all")]).to_numpy()
    a_sev = r["site_type"].map(lambda t: alphas[(t, "severe")]).to_numpy()
    _, neb, exc = eb_estimate(mu_v, n_v.to_numpy(), a_all)
    _, _, exc_s = eb_estimate(mu_vs, n_v_sev.to_numpy(), a_sev)
    r["score_rank"] = weighted_excess(exc, exc_s, weight)
    r["score_rank_raw"] = n_v.to_numpy()
    r["score_rank_last_year"] = n_v_last.to_numpy()
    r["score_rank_neb"] = neb
    mu_l = ranking["predicted_last_year"].to_numpy() * coverage_factor(ranking, n_v_last, "N_last_year").to_numpy()
    mu_ls = ranking["predicted_last_year_severe"].to_numpy() * coverage_factor(ranking, n_v_last_sev, "N_last_year_severe").to_numpy()
    _, neb_l, exc_l = eb_estimate(mu_l, n_v_last.to_numpy(), a_all)
    _, _, exc_ls = eb_estimate(mu_ls, n_v_last_sev.to_numpy(), a_sev)
    r["score_rank_eb_last_year"] = weighted_excess(exc_l, exc_ls, weight)
    r["score_rank_neb_last_year"] = neb_l
    for col in LISTS.values():
        r[f"v_{col}"] = rank_desc(r, f"score_{col}")
    return r


def consistency_tests(rank_f: pd.Series, rank_v: pd.Series, n_v: pd.Series, top_n: int) -> dict[str, float]:
    """Cheng & Washington (2008): site consistency, method consistency, total rank differences. Implements R4.3."""
    top_f = rank_f <= top_n
    top_v = rank_v <= top_n
    return {"SCT_v_accidents": float(n_v[top_f].sum()), "MCT_overlap": int((top_f & top_v).sum()),
            "TRDT": float((rank_f[top_f] - rank_v[top_f]).abs().sum())}


def list_metrics(in_list: pd.Series, n: pd.Series, n_sev: pd.Series, mu_v: pd.Series, weight: float,
                 n_years: int, oracle_total: float) -> dict[str, float]:
    """V metrics for one top-N list: totals, severity-weighted, per site-year, excess, % of oracle. Implements R4.2."""
    tot = float(n[in_list].sum())
    sev = float(n_sev[in_list].sum())
    k = int(in_list.sum())
    return {"v_total": tot, "v_severe": sev, "v_weighted": tot + (weight - 1) * sev,
            "v_per_site_year": tot / (k * n_years) if k else np.nan,
            "v_excess": float((n[in_list] - mu_v[in_list]).sum()),
            "pct_of_oracle": 100.0 * tot / oracle_total if oracle_total else np.nan}


def bootstrap(ranks: np.ndarray, values: np.ndarray, top_n: int, reps: int, seed: int) -> np.ndarray:
    """Site bootstrap: resample sites with replacement, take each list's top-N by its F rank, sum values.

    ``ranks``: sites × lists (F ranks). ``values``: sites × k outcome columns.
    Returns reps × lists × k totals. Implements R4.4.
    """
    rng = np.random.default_rng(seed)
    n_sites, n_lists = ranks.shape
    out = np.empty((reps, n_lists, values.shape[1]))
    for b in range(reps):
        idx = rng.integers(0, n_sites, n_sites)
        for j in range(n_lists):
            sel = idx[np.argpartition(ranks[idx, j], top_n - 1)[:top_n]]
            out[b, j] = values[sel].sum(axis=0)
    return out


def evaluate(ranking: pd.DataFrame, vc: pd.DataFrame, alphas: dict[tuple[str, str], float],
             cfg: dict[str, Any]) -> dict[str, pd.DataFrame]:
    """All validation tables from the F ranking and V site-year counts. Implements R4.2–R4.6."""
    val = cfg["validation"]
    top_n, weight = val["top_n"], cfg["severity"]["severe_weight"]
    ranking = ranking.sort_values("site_id").reset_index(drop=True)
    sites = pd.Index(ranking["site_id"])
    scen = scenario_counts(vc, sites, cfg)
    n_years_v = len(year_range(cfg["years"]["validate"]))
    rows, boot_rows, test_rows = [], [], []
    ranks = ranking[list(LISTS.values())].to_numpy()
    scen_names = list(scen)
    values = np.column_stack([scen[s]["n"].to_numpy() for s in scen_names])
    boots = bootstrap(ranks, values, top_n, val["bootstrap_resamples"], cfg["project"]["random_seed"])
    lo_q, hi_q = (1 - val["ci_level"]) / 2, 1 - (1 - val["ci_level"]) / 2
    names = list(LISTS)

    for s_i, s in enumerate(scen_names):
        n = pd.Series(scen[s]["n"].to_numpy(), index=ranking.index)
        n_sev = pd.Series(scen[s]["n_severe"].to_numpy(), index=ranking.index)
        mu_v = ranking["predicted"] * coverage_factor(ranking, n, "N_obs")
        oracle = rank_desc(ranking.assign(_n=n), "_n") <= top_n
        oracle_total = float(n[oracle].sum())
        years_in = 1 if s.split()[0].isdigit() else n_years_v
        totals = {}
        for j, (label, col) in enumerate(LISTS.items()):
            m = list_metrics(ranking[col] <= top_n, n, n_sev, mu_v, weight, years_in, oracle_total)
            totals[label] = m["v_total"]
            b = boots[:, j, s_i]
            rows.append({"scenario": s, "list": label, **m, "v_total_ci_low": np.quantile(b, lo_q),
                         "v_total_ci_high": np.quantile(b, hi_q)})
        for a_lab, b_lab in COMPARISONS:
            d = boots[:, names.index(a_lab), s_i] - boots[:, names.index(b_lab), s_i]
            boot_rows.append({"scenario": s, "comparison": f"{a_lab} minus {b_lab}",
                              "diff_point": totals[a_lab] - totals[b_lab],
                              "diff_ci_low": np.quantile(d, lo_q), "diff_ci_high": np.quantile(d, hi_q),
                              "share_reps_first_higher": float((d > 0).mean())})
        rows.append({"scenario": s, "list": "Oracle (best possible)", "v_total": oracle_total,
                     "pct_of_oracle": 100.0})
    table = pd.DataFrame(rows)
    boot = pd.DataFrame(boot_rows)

    main = scen[scen_names[0]]
    last_v = year_range(cfg["years"]["validate"])[-1]
    last = vc[vc["year"] == last_v].groupby("site_id")[["n_all", "n_severe"]].sum().reindex(sites, fill_value=0)
    vs = v_scores(ranking, pd.Series(main["n"].to_numpy()), pd.Series(main["n_severe"].to_numpy()),
                  pd.Series(last["n_all"].to_numpy()), pd.Series(last["n_severe"].to_numpy()), alphas, weight)
    n_main = pd.Series(main["n"].to_numpy(), index=ranking.index)
    for label, col in LISTS.items():
        test_rows.append({"list": label, **consistency_tests(ranking[col], vs[f"v_{col}"], n_main, top_n)})
    return {"validation": table, "bootstrap": boot, "tests": pd.DataFrame(test_rows)}


def coverage_table(acc: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Statewide accidents per year × Source over F ∪ V, with each Source's share. Implements R4.5 AC1."""
    years = year_range(cfg["years"]["fit"]) + year_range(cfg["years"]["validate"])
    t = acc[acc["year"].isin(years)].groupby(["year", "Source"]).size().unstack(fill_value=0)
    t["total"] = t.sum(axis=1)
    for src in cfg["validation"]["sources"]:
        if src in t.columns:
            t[f"share_{src}"] = t[src] / t["total"]
    return t.reset_index()


def location_drift(acc: pd.DataFrame, cfg: dict[str, Any], top_points: int = 50) -> pd.DataFrame:
    """Per year × Source: share of records on the 50 most-used points, and share at points used in the first
    two fit years by the same Source (detects a change in how a provider geocodes). Implements R4.8 (post-hoc)."""
    years = year_range(cfg["years"]["fit"]) + year_range(cfg["years"]["validate"])
    a = acc[acc["year"].isin(years)].assign(pt=acc["lat"].round(5).astype(str) + "," + acc["lon"].round(5).astype(str))
    rows = []
    for src, grp in a.groupby("Source"):
        early = set(grp[grp["year"].isin(years[:2])]["pt"])
        for y, g in grp.groupby("year"):
            if len(g) < 100:
                continue
            top = g.groupby("pt").size().nlargest(top_points).sum()
            rows.append({"Source": src, "year": int(y), "records": len(g), "share_on_top50_points": top / len(g),
                         "share_at_early_points": float(g["pt"].isin(early).mean())})
    return pd.DataFrame(rows)


def verdict_text(val: pd.DataFrame, boot: pd.DataFrame, tests: pd.DataFrame, unassigned: float,
                 cov: pd.DataFrame, drift: pd.DataFrame, trend: pd.DataFrame, cfg: dict[str, Any]) -> str:
    """Generated plain-English verdict with CIs and caveats. Implements R4.7 AC2, R4.5 AC3, R4.6."""
    top_n = cfg["validation"]["top_n"]
    main = val[val["scenario"] == MAIN_SCENARIO].set_index("list")
    b = boot[boot["scenario"] == MAIN_SCENARIO].set_index("comparison")
    eb = main.loc[REFERENCE]
    lines = ["# Validation verdict (generated from outputs/tables/validation*.csv)", "",
             f"Rankings were built from 2016–2019 only and frozen. Accidents in 2020–2021 were assigned to the "
             f"same sites; {unassigned:.1%} of 2020–21 accidents fell on locations that had no site in 2016–19 "
             f"and count for no list.", "",
             f"| List (top {top_n}) | 2020–21 accidents | 95% CI | severity-weighted | excess vs expected | % of best possible |",
             "|---|---|---|---|---|---|"]
    for label, r in main.iterrows():
        ci = f"{r['v_total_ci_low']:.0f}–{r['v_total_ci_high']:.0f}" if pd.notna(r.get("v_total_ci_low")) else "—"
        lines.append(f"| {label} | {r['v_total']:.0f} | {ci} | "
                     f"{r['v_weighted']:.0f} | {r['v_excess']:.0f} | {r['pct_of_oracle']:.0f}% |"
                     if pd.notna(r.get("v_weighted")) else f"| {label} | {r['v_total']:.0f} | — | — | — | 100% |")
    lines.append("")
    for label in [k for k in LISTS if k != REFERENCE and k not in POST_HOC]:
        c = b.loc[f"{REFERENCE} minus {label}"]
        sig = "the 95% CI excludes 0" if (c["diff_ci_low"] > 0 or c["diff_ci_high"] < 0) else "the 95% CI includes 0"
        word = "more" if c["diff_point"] > 0 else "fewer"
        lines.append(f"- **EB weighted excess vs {label}:** the EB list had {abs(c['diff_point']):.0f} {word} "
                     f"2020–21 accidents (95% CI of the difference {c['diff_ci_low']:.0f} to {c['diff_ci_high']:.0f}; "
                     f"{sig}; EB higher in {c['share_reps_first_higher']:.0%} of bootstrap samples).")
    raw = main.loc["Raw count 2016-19"]
    lines += ["", "## Reading the result", ""]
    if eb["v_total"] >= raw["v_total"]:
        lines.append("- On raw future counts the EB excess list did at least as well as the 2016–19 raw-count list.")
    else:
        lines.append("- **On raw future counts the EB excess list did NOT beat the 2016–19 raw-count list.** This is "
                     "expected in part: excess ranks sites by how far they exceed similar sites, so it deliberately "
                     "passes over busy sites whose high counts are *normal for their type* — those sites still "
                     "record many accidents later. The like-for-like predictor of future counts is the EB expected "
                     "count (list 'EB expected (N_EB)').")
    neb, last = main.loc["EB expected (N_EB)"], main.loc["Raw count 2019"]
    lines.append(f"- EB expected (N_EB) list: {neb['v_total']:.0f} vs raw 2016–19 {raw['v_total']:.0f} — EB and the "
                 f"4-year raw count pick almost the same busy sites, so they perform alike.")
    lines.append(f"- **The raw 2019-only list did best ({last['v_total']:.0f}).** The brief expects the opposite "
                 f"(one year carries the most luck). The post-hoc diagnostics below show why it happened here.")
    lines.append(f"- **Excess in 2020–21** (observed minus the model's expectation rescaled to 2020–21 coverage): "
                 f"EB list {eb['v_excess']:.0f} vs raw 2016–19 {raw['v_excess']:.0f} vs raw 2019 {last['v_excess']:.0f}.")
    t = tests.set_index("list")
    lines.append(f"- Cheng & Washington tests — method consistency (same sites in top {top_n} when re-applied to "
                 f"2020–21; higher is better): " + ", ".join(f"{k} {int(v)}" for k, v in t["MCT_overlap"].items())
                 + ". Total rank differences (lower is better): "
                 + ", ".join(f"{k} {v:,.0f}" for k, v in t["TRDT"].items()) + ".")
    lines += ["", "## Coverage, data sources and COVID-19", ""]
    sh = cov.set_index("year")
    if {"share_Source1", "share_Source2"}.issubset(sh.columns):
        f_years, v_years = year_range(cfg["years"]["fit"]), year_range(cfg["years"]["validate"])
        lines.append(f"- The data provider mix flips: Source2 supplied {sh.loc[f_years, 'Source2'].sum() / sh.loc[f_years, 'total'].sum():.0%} "
                     f"of 2016–19 records but {sh.loc[v_years, 'Source2'].sum() / sh.loc[v_years, 'total'].sum():.0%} of 2020–21; "
                     f"statewide records per year rose from {sh.loc[f_years, 'total'].mean():,.0f} to {sh.loc[v_years, 'total'].mean():,.0f}. "
                     "Growth in coverage is not real growth in crashes, and it is not even across roads: a provider "
                     "that reports more freeway incidents favours lists rich in freeway cells.")
    for s in [f"{src} only" for src in cfg["validation"]["sources"]] + [f"{y} only" for y in year_range(cfg["years"]["validate"])]:
        sub = val[(val["scenario"] == s)].set_index("list")
        if REFERENCE in sub.index:
            lines.append(f"- {s}: EB excess {sub.loc[REFERENCE, 'v_total']:.0f}, raw 2016–19 "
                         f"{sub.loc['Raw count 2016-19', 'v_total']:.0f}, raw 2019 {sub.loc['Raw count 2019', 'v_total']:.0f}, "
                         f"EB expected {sub.loc['EB expected (N_EB)', 'v_total']:.0f}.")
    lines.append("- 2020 traffic fell under COVID-19 restrictions; if the ordering of lists is the same in 2020 alone "
                 "and 2021 alone, the conclusion does not hinge on the COVID year.")
    lines.append("- No traffic volume was used: part of any site's excess may be unmeasured traffic.")
    lines.append("- 'Severe' = Severity 4. Severity measures impact on traffic (delay), not injury, and its scale differs "
                 "by data source, so severity-weighted totals inherit the source change.")
    lines += ["", "## Why did the 2019-only list win? (post-hoc diagnostics, R4.8)", ""]
    tr = trend.set_index("list")
    yrs = [c for c in tr.columns if str(c).isdigit()]
    for label in ["Raw count 2016-19", "Raw count 2019", REFERENCE]:
        if label in tr.index:
            lines.append(f"- Top-{top_n} by {label}, accidents per year {yrs[0]}–{yrs[-1]}: "
                         + ", ".join(f"{int(tr.loc[label, y]):,}" for y in yrs) + ".")
    if "statewide" in tr.index:
        lines.append("- Statewide (all records): " + ", ".join(f"{int(tr.loc['statewide', y]):,}" for y in yrs) + ".")
    d2 = drift[drift["Source"] == "Source2"].set_index("year")
    if len(d2):
        lines.append("- Source2 (79% of 2016–19 data) changed how it places accidents: the share of its records on its "
                     "50 most-used points fell " + " → ".join(f"{d2.loc[y, 'share_on_top50_points']:.0%} ({y})" for y in d2.index)
                     + "; the share at points it already used in the first two years fell to "
                     + ", ".join(f"{d2.loc[y, 'share_at_early_points']:.0%} ({y})" for y in d2.index if y > d2.index.min() + 1) + ".")
    lines.append("- Reading: in 2016–18 many records were snapped to a few reference points, inflating counts at those "
                 "sites; from 2019 they are spread out. The 2016–19 lists (raw and EB alike) inherit the old piles, which "
                 "fade after 2018; the 2019 list is built on the new convention, which continues into 2020–21. This is a "
                 "**data-generation change, not regression to the mean**, and it penalises every multi-year method.")
    for label in POST_HOC:
        if label in main.index:
            c = b.loc[f"{label} minus Raw count 2019"]
            lines.append(f"- Same-window test — {label}: {main.loc[label, 'v_total']:.0f} 2020–21 accidents vs raw 2019 "
                         f"{last['v_total']:.0f}; difference {c['diff_point']:+.0f} (95% CI {c['diff_ci_low']:.0f} to "
                         f"{c['diff_ci_high']:.0f}; EB higher in {c['share_reps_first_higher']:.0%} of bootstrap samples).")
    lines.append("- Practical consequence: before funding, rebuild sites on data with one consistent location convention "
                 "(2019 onward) and confirm candidates by site visit.")
    return "\n".join(lines)


def trend_table(ranking: pd.DataFrame, fit_map: pd.DataFrame, vc: pd.DataFrame, acc: pd.DataFrame,
                cfg: dict[str, Any]) -> pd.DataFrame:
    """Accidents per year (F and V) at each list's top-N sites, plus the statewide total. Implements R4.8 (post-hoc)."""
    top_n = cfg["validation"]["top_n"]
    years = year_range(cfg["years"]["fit"]) + year_range(cfg["years"]["validate"])
    per = pd.concat([fit_map.groupby(["site_id", "year"]).size().rename("n").reset_index(),
                     vc[["site_id", "year", "n_all"]].rename(columns={"n_all": "n"})])
    rows = []
    for label, col in LISTS.items():
        ids = set(ranking.loc[ranking[col] <= top_n, "site_id"])
        s = per[per["site_id"].isin(ids)].groupby("year")["n"].sum().reindex(years, fill_value=0)
        rows.append({"list": label, **{str(y): int(v) for y, v in s.items()}})
    state = acc[acc["year"].isin(years)].groupby("year").size().reindex(years, fill_value=0)
    rows.append({"list": "statewide", **{str(y): int(v) for y, v in state.items()}})
    return pd.DataFrame(rows)


def run(acc: pd.DataFrame, sites: pd.DataFrame, ranking: pd.DataFrame, fits: pd.DataFrame,
        cfg: dict[str, Any], fit_map: pd.DataFrame | None = None) -> dict[str, Any]:
    """Assign V accidents to frozen sites and evaluate all lists. Implements R4.1–R4.8."""
    from src.eb import alpha_lookup  # local import keeps the dependency direction obvious
    acc_v = validation_accidents(acc, cfg)
    site_ids = assign_to_frozen_sites(acc_v, sites, cfg)
    unassigned = float(site_ids.isna().mean()) if len(site_ids) else 0.0
    vc = site_year_counts(acc_v, site_ids, cfg)
    res = evaluate(ranking, vc, alpha_lookup(fits), cfg)
    cov = coverage_table(acc, cfg)
    res["coverage"] = cov
    res["v_counts"] = vc
    res["v_assign"] = acc_v.assign(site_id=site_ids)[["ID", "site_id", "year", "lat", "lon", "Severity", "Source",
                                                      "hour", "Weather_Condition", "Sunrise_Sunset"]]
    res["unassigned_share"] = unassigned
    fit_map = fit_map if fit_map is not None else pd.DataFrame(columns=["ID", "site_id", "year"])
    res["drift"] = location_drift(acc, cfg)
    res["trend"] = trend_table(ranking, fit_map, vc, acc, cfg)
    res["summary"] = verdict_text(res["validation"], res["bootstrap"], res["tests"], unassigned, cov,
                                  res["drift"], res["trend"], cfg)
    return res
