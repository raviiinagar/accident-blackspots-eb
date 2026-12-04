"""Count models per site type: Poisson, over-dispersion tests, NB2, decision, predictions.

Implements R2.3–R2.6.
"""
from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

from src.config import require_years, year_range
from src.features import model_frame

OUTCOMES = {"all": "n_all", "severe": "n_severe"}


def build_formula(df: pd.DataFrame, y: str, use_county: bool = True) -> str:
    """Formula with only the predictors that vary in ``df`` (avoids singular designs). Implements R2.2 AC2."""
    terms = []
    if df["road_class"].nunique() > 1:
        terms.append("C(road_class)")
    terms += [c for c in ["signal", "stop", "crossing"] if df[c].nunique() > 1]
    if use_county and df["county_group"].nunique() > 1:
        terms.append("C(county_group)")
    if df["year"].nunique() > 1:
        terms.append("C(year)")
    return f"{y} ~ " + (" + ".join(terms) if terms else "1")


def pearson_dispersion(res: Any) -> float:
    """Pearson χ² divided by residual degrees of freedom of a GLM fit. Implements R2.4 AC1."""
    return float(res.pearson_chi2 / res.df_resid)


def cameron_trivedi(y: np.ndarray, mu: np.ndarray) -> tuple[float, float, float]:
    """Cameron–Trivedi auxiliary regression ((y−μ)²−y)/μ = α·μ + e; returns (α̂, t, one-sided p). Implements R2.4 AC1."""
    aux = ((y - mu) ** 2 - y) / mu
    res = sm.OLS(aux, mu).fit()
    alpha, t = float(res.params[0]), float(res.tvalues[0])
    return alpha, t, float(stats.t.sf(t, res.df_resid))


def lr_test_alpha(llf_nb: float, llf_pois: float) -> tuple[float, float]:
    """LR test of α = 0 with the boundary correction p = 0.5·P(χ²₁ > LR). Implements R2.4 AC1."""
    lr = max(0.0, 2.0 * (llf_nb - llf_pois))
    return lr, float(0.5 * stats.chi2.sf(lr, 1))


def fit_poisson(df: pd.DataFrame, formula: str) -> Any:
    """Poisson GLM fit. Implements R2.3."""
    return smf.glm(formula, data=df, family=sm.families.Poisson()).fit()


def fit_nb2(df: pd.DataFrame, formula: str, start: np.ndarray, maxiter: int) -> Any | None:
    """NB2 by maximum likelihood with cluster-robust SEs by site; ``None`` if it fails. Implements R2.5 AC1."""
    groups = pd.factorize(df["site_id"])[0]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = smf.negativebinomial(formula, data=df, loglike_method="nb2").fit(
                start_params=np.append(start, 0.5), method="newton", maxiter=maxiter, disp=0,
                cov_type="cluster", cov_kwds={"groups": groups})
    except (np.linalg.LinAlgError, ValueError):
        return None
    ok = res.mle_retvals.get("converged", False) and np.isfinite(res.params).all() and res.params["alpha"] > 0
    return res if ok else None


def choose_model(lr_p: float, pearson: float, nb_ok: bool, level: float) -> str:
    """Decision rule: NB2 if LR p < level and Pearson χ²/df > 1 (and NB2 converged), else Poisson. Implements R2.5 AC2."""
    return "nb2" if (nb_ok and lr_p < level and pearson > 1.0) else "poisson"


def _coef_rows(res: Any, site_type: str, outcome: str, model: str) -> list[dict[str, Any]]:
    """Coefficient rows for the output table. Implements R2.3 AC1, R2.5 AC1."""
    return [{"site_type": site_type, "outcome": outcome, "model": model, "term": term,
             "coef": float(res.params[term]), "se": float(res.bse[term]), "p": float(res.pvalues[term])}
            for term in res.params.index]


def fit_one(df: pd.DataFrame, site_type: str, outcome: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """Fit Poisson and NB2 for one site type and outcome, run the tests and choose. Implements R2.3–R2.5."""
    y = OUTCOMES[outcome]
    formula = build_formula(df, y)
    pois = fit_poisson(df, formula)
    mu_p = pois.predict(df).to_numpy()
    pearson = pearson_dispersion(pois)
    ct_a, ct_t, ct_p = cameron_trivedi(df[y].to_numpy(float), mu_p)
    nb = fit_nb2(df, formula, pois.params.to_numpy(), cfg["model"]["maxiter"])
    note = ""
    if nb is None and "county_group" in formula:
        formula = build_formula(df, y, use_county=False)
        pois = fit_poisson(df, formula)
        mu_p = pois.predict(df).to_numpy()
        nb = fit_nb2(df, formula, pois.params.to_numpy(), cfg["model"]["maxiter"])
        note = "NB2 refit without county_group (convergence)"
    lr, lr_p = lr_test_alpha(nb.llf if nb is not None else pois.llf, pois.llf)
    chosen = choose_model(lr_p, pearson, nb is not None, cfg["model"]["test_level"])
    alpha = float(nb.params["alpha"]) if (nb is not None and chosen == "nb2") else 0.0
    mu = nb.predict(df).to_numpy() if chosen == "nb2" else mu_p
    ci = nb.conf_int().loc["alpha"].tolist() if nb is not None else [np.nan, np.nan]
    fit = {"site_type": site_type, "outcome": outcome, "formula": formula, "n_rows": len(df),
           "n_sites": df["site_id"].nunique(), "sum_y": float(df[y].sum()), "sum_mu": float(mu.sum()),
           "poisson_llf": pois.llf, "poisson_aic": pois.aic, "poisson_bic": pois.bic_llf,
           "pearson_chi2_df": pearson, "ct_alpha": ct_a, "ct_t": ct_t, "ct_p": ct_p,
           "nb2_llf": nb.llf if nb is not None else np.nan, "nb2_aic": nb.aic if nb is not None else np.nan,
           "nb2_bic": nb.bic if nb is not None else np.nan,
           "nb2_alpha": float(nb.params["alpha"]) if nb is not None else np.nan,
           "nb2_alpha_ci_low": ci[0], "nb2_alpha_ci_high": ci[1],
           "lr_stat": lr, "lr_p": lr_p, "chosen": chosen, "alpha_used": alpha, "note": note}
    coefs = _coef_rows(pois, site_type, outcome, "poisson")
    if nb is not None:
        coefs += _coef_rows(nb, site_type, outcome, "nb2")
    return {"fit": fit, "coefs": coefs, "mu": mu, "mu_poisson": mu_p}


def mean_variance_bins(y: np.ndarray, mu: np.ndarray, n_bins: int = 12) -> pd.DataFrame:
    """Observed mean and variance of counts by quantile bin of predicted μ. Implements R2.4 AC2."""
    df = pd.DataFrame({"y": y, "mu": mu})
    df["bin"] = pd.qcut(df["mu"], q=n_bins, duplicates="drop")
    g = df.groupby("bin", observed=True)
    return pd.DataFrame({"mu_mean": g["mu"].mean(), "y_mean": g["y"].mean(), "y_var": g["y"].var(),
                         "n": g.size()}).reset_index(drop=True)


def model_choice_text(fits: pd.DataFrame) -> str:
    """Plain-English explanation of the Poisson vs NB2 choice, citing the test numbers. Implements R2.5 AC3."""
    lines = ["# Model choice: Poisson or negative binomial?", ""]
    for _, r in fits.iterrows():
        verdict = "negative binomial (NB2)" if r["chosen"] == "nb2" else "Poisson"
        lines.append(f"**{r['site_type'].title()} sites, {r['outcome']} accidents** "
                     f"({int(r['n_sites']):,} sites × years = {int(r['n_rows']):,} rows). "
                     f"If counts were Poisson, their variance would equal their mean and Pearson χ²/df "
                     f"would be ≈ 1. It is **{r['pearson_chi2_df']:.2f}**. The Cameron–Trivedi test "
                     f"estimates α = {r['ct_alpha']:.3f} (t = {r['ct_t']:.1f}, one-sided p = {r['ct_p']:.2g}). "
                     f"NB2 estimates α = {r['nb2_alpha']:.3f} (95% CI {r['nb2_alpha_ci_low']:.3f}–"
                     f"{r['nb2_alpha_ci_high']:.3f}); the likelihood-ratio test of α = 0 gives LR = "
                     f"{r['lr_stat']:.1f}, p = {r['lr_p']:.2g}; AIC {r['poisson_aic']:.0f} (Poisson) vs "
                     f"{r['nb2_aic']:.0f} (NB2). **Chosen: {verdict}.** "
                     + ("Sites differ in risk far more than chance alone explains (unobserved traffic volume, "
                        "geometry, coverage), so a Poisson model would be over-confident and EB would trust "
                        "each site's own count too much or too little. NB2 gives the α that sets the EB weight."
                        if r["chosen"] == "nb2" else
                        "There is no significant extra variation, so EB weights reduce to the model prediction.")
                     + (f" Note: {r['note']}." if r["note"] else ""))
        lines.append("")
    return "\n".join(lines)


def run(panel: pd.DataFrame, cfg: dict[str, Any]) -> dict[str, Any]:
    """Fit all models (site type × outcome); return predictions and tables. Implements R2.3–R2.6."""
    require_years(panel, year_range(cfg["years"]["fit"]), "model fitting")
    preds, fits, coefs, mv = [], [], [], []
    for site_type in sorted(panel["site_type"].unique()):
        df = model_frame(panel, site_type)
        pred = df[["site_id", "year"]].copy()
        for outcome in OUTCOMES:
            res = fit_one(df, site_type, outcome, cfg)
            fits.append(res["fit"])
            coefs += res["coefs"]
            pred[f"mu_{outcome}"] = res["mu"]
            if outcome == "all":
                b = mean_variance_bins(df["n_all"].to_numpy(float), res["mu_poisson"])
                b["site_type"], b["alpha"] = site_type, res["fit"]["nb2_alpha"]
                mv.append(b)
        preds.append(pred)
    predictions = pd.concat(preds, ignore_index=True)
    predictions["year"] = predictions["year"].astype(int)
    fits_df = pd.DataFrame(fits)
    return {"predictions": predictions, "fits": fits_df, "coefs": pd.DataFrame(coefs),
            "mean_variance": pd.concat(mv, ignore_index=True), "choice_text": model_choice_text(fits_df)}
