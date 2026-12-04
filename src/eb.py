"""Empirical Bayes (HSM Part C), severity weighting, ranking, sensitivity and rank flips.

Implements R3.1–R3.4.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from src.config import require_years, year_range


def eb_estimate(mu_sum: np.ndarray, n_obs: np.ndarray, alpha: float | np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """HSM EB: w = 1/(1+α·Σμ), N_EB = w·Σμ + (1−w)·N, excess = N_EB − Σμ. Implements R3.1.

    With α = 0 (Poisson) the weight is 1 and N_EB equals the prediction (R3.1 AC3).
    """
    mu_sum = np.asarray(mu_sum, dtype=float)
    n_obs = np.asarray(n_obs, dtype=float)
    w = 1.0 / (1.0 + np.asarray(alpha, dtype=float) * mu_sum)
    n_eb = w * mu_sum + (1.0 - w) * n_obs
    return w, n_eb, n_eb - mu_sum


def weighted_excess(excess_all: np.ndarray, excess_severe: np.ndarray, weight: float) -> np.ndarray:
    """Severity-weighted excess = excess_all + (W − 1)·excess_severe. Implements R3.2 AC1, A22."""
    return np.asarray(excess_all, float) + (weight - 1.0) * np.asarray(excess_severe, float)


def rank_desc(df: pd.DataFrame, score: str) -> pd.Series:
    """Rank 1..n by ``score`` descending with ties broken by ``site_id``. Implements R3.3 AC2, A16."""
    order = df.sort_values([score, "site_id"], ascending=[False, True]).index
    return pd.Series(np.arange(1, len(df) + 1), index=order).reindex(df.index)


def alpha_lookup(fits: pd.DataFrame) -> dict[tuple[str, str], float]:
    """Map (site_type, outcome) → α used in EB (0 for Poisson). Implements R3.1."""
    return {(r.site_type, r.outcome): float(r.alpha_used) for r in fits.itertuples()}


def site_totals(panel: pd.DataFrame, predictions: pd.DataFrame, last_year: int) -> pd.DataFrame:
    """Per-site sums over F of observed and predicted counts, plus the last-year count. Implements R3.1, R4.2."""
    m = panel.merge(predictions, on=["site_id", "year"], how="left")
    g = m.groupby("site_id")
    out = pd.DataFrame({"N_obs": g["n_all"].sum(), "N_obs_severe": g["n_severe"].sum(),
                        "predicted": g["mu_all"].sum(), "predicted_severe": g["mu_severe"].sum()})
    ly = m[m["year"] == last_year].groupby("site_id")
    out["N_last_year"] = ly["n_all"].sum()
    out["N_last_year_severe"] = ly["n_severe"].sum()
    out["predicted_last_year"] = ly["mu_all"].sum()
    out["predicted_last_year_severe"] = ly["mu_severe"].sum()
    return out.fillna(0).reset_index()


def build_ranking(sites: pd.DataFrame, totals: pd.DataFrame, alphas: dict[tuple[str, str], float], weight: float) -> pd.DataFrame:
    """EB for all and severe accidents per site, weighted excess and ranks. Implements R3.1–R3.3."""
    r = sites.merge(totals, on="site_id", how="left")
    a_all = r["site_type"].map(lambda t: alphas[(t, "all")]).to_numpy()
    a_sev = r["site_type"].map(lambda t: alphas[(t, "severe")]).to_numpy()
    r["w"], r["N_EB"], r["excess"] = eb_estimate(r["predicted"], r["N_obs"], a_all)
    r["w_severe"], r["N_EB_severe"], r["excess_severe"] = eb_estimate(r["predicted_severe"], r["N_obs_severe"], a_sev)
    r["weighted_excess"] = weighted_excess(r["excess"], r["excess_severe"], weight)
    # Post-hoc same-window variant (R4.8): EB on the last fit year only, like-for-like with the raw last-year count.
    _, r["N_EB_last_year"], exc_ly = eb_estimate(r["predicted_last_year"], r["N_last_year"], a_all)
    _, _, exc_ly_s = eb_estimate(r["predicted_last_year_severe"], r["N_last_year_severe"], a_sev)
    r["weighted_excess_last_year"] = weighted_excess(exc_ly, exc_ly_s, weight)
    r["rank"] = rank_desc(r, "weighted_excess")
    r["rank_raw"] = rank_desc(r, "N_obs")
    r["rank_last_year"] = rank_desc(r, "N_last_year")
    r["rank_neb"] = rank_desc(r, "N_EB")
    r["rank_eb_last_year"] = rank_desc(r, "weighted_excess_last_year")
    r["rank_neb_last_year"] = rank_desc(r, "N_EB_last_year")
    cols = ["rank", "site_id", "site_type", "road_class", "street", "county", "lat", "lon",
            "signal", "stop", "crossing", "N_obs", "N_obs_severe", "N_last_year", "N_last_year_severe",
            "predicted", "predicted_severe", "predicted_last_year", "predicted_last_year_severe",
            "w", "N_EB", "excess", "w_severe", "N_EB_severe", "excess_severe", "weighted_excess",
            "N_EB_last_year", "weighted_excess_last_year",
            "rank_raw", "rank_last_year", "rank_neb", "rank_eb_last_year", "rank_neb_last_year"]
    return r[cols].sort_values("rank").reset_index(drop=True)


def severity_sensitivity(ranking: pd.DataFrame, weights: list[float], base: float, top_n: int) -> pd.DataFrame:
    """Overlap of the top-N under different severe weights W with the base W. Implements R3.2 AC3."""
    def top(w: float) -> set[str]:
        tmp = ranking.assign(score=weighted_excess(ranking["excess"], ranking["excess_severe"], w))
        return set(tmp.sort_values(["score", "site_id"], ascending=[False, True])["site_id"].head(top_n))
    ref = top(base)
    return pd.DataFrame([{"severe_weight": w, "overlap_with_base": len(top(w) & ref), "base_weight": base,
                          "top_n": top_n} for w in weights])


def rank_flips(ranking: pd.DataFrame, pool: int, k: int = 5) -> tuple[pd.DataFrame, str]:
    """The k sites in either top-``pool`` with the largest raw-vs-EB rank difference, with reasons. Implements R3.4."""
    cand = ranking[(ranking["rank"] <= pool) | (ranking["rank_raw"] <= pool)].copy()
    cand["rank_diff"] = (cand["rank"] - cand["rank_raw"]).abs()
    top = cand.sort_values(["rank_diff", "site_id"], ascending=[False, True]).head(k)
    lines = ["# Why raw-count rank and EB rank differ (5 largest flips)", ""]
    for r in top.itertuples():
        ratio = r.N_obs / r.predicted if r.predicted > 0 else np.inf
        if r.rank_raw < r.rank:
            why = (f"many accidents (N = {r.N_obs}) but similar {r.road_class} {r.site_type}s are expected to have "
                   f"{r.predicted:.1f}, so the site is only {ratio:.1f}× its expectation; EB keeps most of the "
                   f"count but little of it is *excess* — likely busy rather than badly designed.")
        else:
            why = (f"fewer accidents (N = {r.N_obs}) but a {r.road_class} {r.site_type} is expected to have only "
                   f"{r.predicted:.1f}; at {ratio:.1f}× its expectation with weight w = {r.w:.2f} on the prediction, "
                   f"the EB estimate stays well above μ, so the excess is large.")
        lines.append(f"- **{r.street}** ({r.county}, {r.site_id}): raw rank {r.rank_raw}, EB rank {r.rank} — {why}")
    lines += ["", "Regression to the mean: a raw count mixes long-run risk with luck. EB pulls each count "
              "toward what similar sites record, by an amount set by α and μ, so lucky-bad sites drop and "
              "consistently-above-expectation sites rise."]
    return top, "\n".join(lines)


def run(panel: pd.DataFrame, predictions: pd.DataFrame, fits: pd.DataFrame, sites: pd.DataFrame,
        cfg: dict[str, Any]) -> dict[str, Any]:
    """Compute the EB ranking and its sensitivity tables. Implements R3.1–R3.4."""
    require_years(panel, year_range(cfg["years"]["fit"]), "EB and ranking")
    require_years(predictions, year_range(cfg["years"]["fit"]), "EB and ranking")
    totals = site_totals(panel, predictions, cfg["years"]["last_fit_year_baseline"])
    sev = cfg["severity"]
    ranking = build_ranking(sites, totals, alpha_lookup(fits), sev["severe_weight"])
    sens = severity_sensitivity(ranking, sev["sensitivity_weights"], sev["severe_weight"], cfg["validation"]["top_n"])
    flips, flips_text = rank_flips(ranking, cfg["validation"]["top_flips_pool"])
    return {"ranking": ranking, "sensitivity": sens, "flips": flips, "flips_text": flips_text}
