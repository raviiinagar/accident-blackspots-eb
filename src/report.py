"""Figures, maps and site sheets. Implements R0.5 AC3, R1.2 AC2, R1.6, R2.4 AC2, R4.7, R6.1–R6.3, R5.2."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import folium
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

from src.validate import MAIN_SCENARIO  # noqa: E402

TYPE_COLOURS = {"intersection": "#d1495b", "segment": "#00798c"}
LIST_STYLE = {"EB weighted excess": ("#d1495b", ""), "Raw count 2016-19": ("#8d99ae", ""),
              "Raw count 2019": ("#5c677d", ""), "EB expected (N_EB)": ("#edae49", ""),
              "EB weighted excess, 2019 only (post-hoc)": ("#d1495b", "//"),
              "EB expected, 2019 only (post-hoc)": ("#edae49", "//")}
NO_VOLUME = "No traffic volume was available: part of any site's excess may reflect unmeasured traffic."
# OpenStreetMap's own tile servers block pages opened from a local file (no Referer header), and
# CARTO now requires an API key; Esri's World Street Map serves tiles without either.
TILES = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
TILES_ATTR = "Tiles &copy; Esri &mdash; Esri, HERE, Garmin, USGS, NGA, EPA, USDA, NPS"
SEVERITY_NOTE = "Severity = impact on traffic (delay), not injury; its scale differs by data source."


def _save(fig: plt.Figure, path: Path) -> None:
    """Save and close a matplotlib figure. Implements R6.1–R6.3."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_year_source(acc: pd.DataFrame, path: Path) -> None:
    """Stacked bars of accidents per year by Source (coverage drift evidence). Implements R0.5 AC3."""
    t = acc.groupby(["year", "Source"]).size().unstack(fill_value=0)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    bottom = np.zeros(len(t))
    for i, src in enumerate(t.columns):
        ax.bar(t.index.astype(str), t[src], bottom=bottom, label=src, color=["#00798c", "#edae49", "#8d99ae"][i % 3])
        bottom += t[src].to_numpy()
    ax.set_ylabel("accidents in VA (after cleaning)")
    ax.set_title("Records per year by data source — coverage changes, not only crashes")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def plot_eps_choice(dist: np.ndarray, eps: float, path: Path) -> None:
    """Histogram of nearest-neighbour distances between unique junction locations with eps marked. Implements R1.2 AC2."""
    fig, ax = plt.subplots(figsize=(8, 4.2))
    bins = np.arange(0, 505, 5)
    ax.hist(np.clip(dist, 0, 500), bins=bins, color="#00798c")
    ax.axvline(eps, color="#d1495b", lw=2, label=f"eps = {eps:.0f} m")
    ax.set_yscale("log")
    ax.set_xlabel("distance to nearest other junction-flagged location (m), 2016–2019, clipped at 500")
    ax.set_ylabel("locations (log scale)")
    ax.set_title("Re-geocodes of the same junction fall off steeply to ~50 m; beyond it the tail is flat")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def _background(ax: plt.Axes, acc: pd.DataFrame) -> None:
    """Light-grey point cloud of accidents that traces the road network. Implements R1.6, R6.1."""
    ax.scatter(acc["lon"], acc["lat"], s=0.2, c="#cfd4da", linewidths=0, rasterized=True)
    ax.set_aspect(1 / np.cos(np.radians(37.5)))
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


def plot_sites_map(acc_fit: pd.DataFrame, sites: pd.DataFrame, path: Path) -> None:
    """Static map of all sites coloured by type. Implements R1.6 AC1."""
    fig, ax = plt.subplots(figsize=(11, 6))
    _background(ax, acc_fit)
    for t, grp in sites.groupby("site_type"):
        ax.scatter(grp["lon"], grp["lat"], s=np.clip(grp["n_fit"], 1, 40) * 0.6, c=TYPE_COLOURS[t],
                   alpha=0.6, linewidths=0, label=f"{t} ({len(grp):,})")
    ax.legend(frameon=False, loc="lower right", markerscale=4)
    ax.set_title("Sites built from 2016–2019 accidents (size ∝ accidents)")
    _save(fig, path)


def sites_folium(sites: pd.DataFrame, path: Path) -> None:
    """Interactive map of all sites, coloured by type. Implements R1.6 AC1."""
    m = folium.Map(location=[float(sites["lat"].median()), float(sites["lon"].median())], zoom_start=7, tiles=TILES, attr=TILES_ATTR, prefer_canvas=True)
    for t, grp in sites.groupby("site_type"):
        layer = folium.FeatureGroup(name=f"{t} sites ({len(grp):,})")
        for r in grp.itertuples():
            folium.CircleMarker([r.lat, r.lon], radius=2 + min(r.n_fit, 30) ** 0.5, color=TYPE_COLOURS[t],
                                weight=0, fill=True, fill_opacity=0.6,
                                tooltip=f"{r.site_id} {r.street} ({r.road_class}) — {r.n_fit} accidents 2016-19").add_to(layer)
        layer.add_to(m)
    folium.LayerControl().add_to(m)
    path.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(path))


def plot_mean_variance(mv: pd.DataFrame, path: Path) -> None:
    """Observed variance vs mean by bin of predicted μ, with Poisson and NB2 curves. Implements R2.4 AC2."""
    types = sorted(mv["site_type"].unique())
    fig, axes = plt.subplots(1, len(types), figsize=(5.2 * len(types), 4.2), squeeze=False)
    for ax, t in zip(axes[0], types):
        d = mv[mv["site_type"] == t]
        alpha = float(d["alpha"].iat[0])
        x = np.linspace(max(d["y_mean"].min(), 1e-3), d["y_mean"].max() * 1.05, 100)
        ax.scatter(d["y_mean"], d["y_var"], color="#2b2d42", zorder=3, label="observed (bins of predicted μ)")
        ax.plot(x, x, color="#8d99ae", ls="--", label="Poisson: Var = μ")
        ax.plot(x, x + alpha * x ** 2, color="#d1495b", label=f"NB2: Var = μ + {alpha:.2f}μ²")
        ax.set_xlabel("mean accidents per site-year")
        ax.set_ylabel("variance")
        ax.set_title(f"{t} sites")
        ax.legend(frameon=False, fontsize=8)
        ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def plot_ranking_comparison(val: pd.DataFrame, path: Path) -> None:
    """V accidents per top-50 list with bootstrap 95% CIs, and V excess. Implements R4.7, R6.2."""
    d = val[(val["scenario"] == MAIN_SCENARIO) & (val["list"] != "Oracle (best possible)")]
    oracle = val[(val["scenario"] == MAIN_SCENARIO) & (val["list"] == "Oracle (best possible)")]["v_total"].iat[0]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    y = np.arange(len(d))
    err = np.vstack([d["v_total"] - d["v_total_ci_low"], d["v_total_ci_high"] - d["v_total"]])
    colours = [LIST_STYLE.get(k, ("#adb5bd", ""))[0] for k in d["list"]]
    hatches = [LIST_STYLE.get(k, ("#adb5bd", ""))[1] for k in d["list"]]
    bars = axes[0].barh(y, d["v_total"], xerr=err, color=colours, capsize=4, edgecolor="white")
    axes[0].axvline(oracle, color="#2b2d42", ls=":", label=f"best possible top 50 = {oracle:,.0f}")
    axes[0].set_yticks(y, d["list"])
    axes[0].invert_yaxis()
    axes[0].set_xlabel("accidents in 2020–21 at the 50 sites (95% bootstrap CI)")
    axes[0].legend(frameon=False, loc="upper right", fontsize=8)
    bars2 = axes[1].barh(y, d["v_excess"], color=colours, edgecolor="white")
    for bs in (bars, bars2):
        for bar, h in zip(bs, hatches):
            bar.set_hatch(h)
    axes[1].set_yticks(y, [""] * len(d))
    axes[1].invert_yaxis()
    axes[1].axvline(0, color="black", lw=0.8)
    axes[1].set_xlabel("2020–21 excess: observed − expected for similar sites")
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Ranked on 2016–2019, tested on 2020–2021", x=0.02, ha="left")
    _save(fig, path)


def top50_folium(top: pd.DataFrame, path: Path) -> None:
    """Interactive map of the top-50 sites with ranking popups. Implements R6.1 AC1."""
    m = folium.Map(location=[top["lat"].mean(), top["lon"].mean()], zoom_start=7, tiles=TILES, attr=TILES_ATTR)
    for r in top.itertuples():
        html = (f"<b>#{r.rank} {r.street}</b><br>{r.county} — {r.site_type}, {r.road_class}<br>"
                f"Accidents 2016–19: {r.N_obs} (severe {r.N_obs_severe})<br>Expected for similar sites: {r.predicted:.1f}<br>"
                f"EB estimate: {r.N_EB:.1f}<br>Weighted excess: {r.weighted_excess:.1f}<br><i>{NO_VOLUME}<br>{SEVERITY_NOTE}</i>")
        folium.CircleMarker([r.lat, r.lon], radius=5 + r.weighted_excess ** 0.5 / 2, color=TYPE_COLOURS[r.site_type],
                            fill=True, fill_opacity=0.8, popup=folium.Popup(html, max_width=320),
                            tooltip=f"#{r.rank} {r.street}").add_to(m)
        folium.Marker([r.lat, r.lon], icon=folium.DivIcon(html=f"<div style='font-size:10px;font-weight:bold'>{r.rank}</div>")).add_to(m)
    path.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(path))


def plot_top50_map(acc_fit: pd.DataFrame, top: pd.DataFrame, path: Path) -> None:
    """Static map of the top-50 sites over the accident point cloud. Implements R6.1 AC2."""
    fig, ax = plt.subplots(figsize=(11, 6))
    _background(ax, acc_fit)
    for t in ["segment", "intersection"]:  # intersections drawn last so they stay visible
        grp = top[top["site_type"] == t]
        ax.scatter(grp["lon"], grp["lat"], s=30 + grp["weighted_excess"] * 1.5, c=TYPE_COLOURS[t], alpha=0.8,
                   edgecolors="white", linewidths=0.6, label=f"{t} ({len(grp)})")
    for r in top.head(10).itertuples():
        ax.annotate(str(r.rank), (r.lon, r.lat), fontsize=8, fontweight="bold", xytext=(3, 3), textcoords="offset points")
    ax.legend(frameon=False, loc="lower right")
    ax.set_title("Top 50 sites by severity-weighted EB excess (2016–2019); labels = rank 1–10")
    _save(fig, path)


def hypotheses(acc_site: pd.DataFrame, site: pd.Series, th: dict[str, float]) -> list[str]:
    """Rule-based countermeasure themes for field inspection (not conclusions). Implements R6.3 AC2."""
    out = []
    night = acc_site["Sunrise_Sunset"].eq("Night").mean()
    adverse = acc_site["Weather_Condition"].fillna("").str.contains("Rain|Snow|Fog|Ice|Sleet|Drizzle|Storm|Mist", case=False).mean()
    peak = acc_site["hour"].isin([7, 8, 9, 16, 17, 18]).mean()
    if site["road_class"] == "freeway":
        out.append("Interchange/merge review: ramp spacing, weaving length, advance signing, lane-drop warning.")
    if peak > th["peak_share"]:
        out.append(f"{peak:.0%} of accidents in peak hours: queue-end warning, variable speed or ramp metering.")
    if night > th["night_share"]:
        out.append(f"{night:.0%} at night: lighting, delineation, retro-reflective markings.")
    if adverse > th["adverse_weather_share"]:
        out.append(f"{adverse:.0%} in adverse weather: skid resistance, drainage, wet-weather signing.")
    if bool(site["signal"]):
        out.append("Signalised: check phasing (protected left turns), clearance intervals, signal visibility.")
    elif site["site_type"] == "intersection":
        out.append("Unsignalised junction: sight distance, priority control, turning-lane provision.")
    if not out:
        out.append("No dominant pattern: start with a site visit and police crash reports.")
    return out


def site_sheet(site: pd.Series, acc_site: pd.DataFrame, context: pd.DataFrame, years: list[int],
               v_years: list[int], cfg: dict[str, Any], path: Path) -> None:
    """One-page A4 PDF site sheet. Implements R6.3, R5.2."""
    fig = plt.figure(figsize=(8.27, 11.69))
    gs = fig.add_gridspec(5, 2, height_ratios=[0.9, 2.3, 1.6, 1.6, 2.2], hspace=0.55, wspace=0.3)
    head = fig.add_subplot(gs[0, :])
    head.axis("off")
    flags = ", ".join(n for n in ["signal", "stop", "crossing"] if bool(site[n])) or "none"
    head.text(0, 1, f"Rank #{int(site['rank'])} — {site['street']}", fontsize=16, fontweight="bold", va="top")
    head.text(0, 0.55, f"{site['county']}  |  {site['site_type']}, {site['road_class']} road  |  flags: {flags}  |  "
              f"{site['site_id']}  |  {site['lat']:.5f}, {site['lon']:.5f}", fontsize=9, va="top")
    head.text(0, 0.25, f"2016–19: observed {int(site['N_obs'])} accidents ({int(site['N_obs_severe'])} severe) | expected for "
              f"similar sites {site['predicted']:.1f} | EB estimate {site['N_EB']:.1f}", fontsize=9, va="top")
    head.text(0, -0.05, f"Excess {site['excess']:.1f} | severity-weighted excess {site['weighted_excess']:.1f} | "
              f"EB weight on prediction w = {site['w']:.3f}", fontsize=9, va="top")

    ax = fig.add_subplot(gs[1, 0])
    ax.scatter(context["lon"], context["lat"], s=3, c="#cfd4da", linewidths=0)
    f_pts = acc_site[acc_site["year"].isin(years)]
    v_pts = acc_site[acc_site["year"].isin(v_years)]
    ax.scatter(f_pts["lon"], f_pts["lat"], s=10, c="#d1495b", alpha=0.6, linewidths=0, label="2016–19 (ranking)")
    ax.scatter(v_pts["lon"], v_pts["lat"], s=10, c="#00798c", alpha=0.5, linewidths=0, label="2020–21 (after ranking)")
    ax.scatter([site["lon"]], [site["lat"]], marker="x", c="black", s=60, label="site centre")
    ax.set_aspect(1 / np.cos(np.radians(site["lat"])))
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(f"Location (grey = other accidents within {cfg['report']['sheet_radius_m']} m)", fontsize=9)
    ax.legend(fontsize=7, frameon=False, loc="lower left")

    ax = fig.add_subplot(gs[1, 1])
    all_years = years + v_years
    counts = acc_site.groupby("year").size().reindex(all_years, fill_value=0)
    ax.bar([str(y) for y in all_years], counts, color=["#d1495b" if y in years else "#00798c" for y in all_years])
    ax.axhline(site["predicted"] / len(years), color="#2b2d42", ls="--", lw=1, label="expected/yr (2016–19 model)")
    ax.axhline(site["N_EB"] / len(years), color="#edae49", lw=1.5, label="EB estimate/yr")
    ax.set_title("Accidents per year (teal = after ranking)", fontsize=9)
    ax.legend(fontsize=7, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)

    ax = fig.add_subplot(gs[2, 0])
    sev = acc_site["Severity"].value_counts().reindex([1, 2, 3, 4], fill_value=0)
    ax.bar([f"Sev {i}" for i in sev.index], sev, color="#8d99ae")
    ax.set_title("Severity mix 2016–21", fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)

    ax = fig.add_subplot(gs[2, 1])
    hrs = acc_site["hour"].value_counts().reindex(range(24), fill_value=0)
    ax.bar(hrs.index, hrs, color="#00798c")
    ax.set_title("Hour of day, 2016–21", fontsize=9)
    ax.set_xticks([0, 6, 12, 18, 23])
    ax.spines[["top", "right"]].set_visible(False)

    ax = fig.add_subplot(gs[3, 0])
    w = acc_site["Weather_Condition"].fillna("Unknown").value_counts().head(5)
    ax.barh(w.index[::-1], w.to_numpy()[::-1], color="#8d99ae")
    ax.set_title("Top weather conditions, 2016–21", fontsize=9)
    ax.tick_params(labelsize=7)
    ax.spines[["top", "right"]].set_visible(False)

    ax = fig.add_subplot(gs[3, 1])
    light = acc_site["Sunrise_Sunset"].fillna("Unknown").value_counts()
    ax.bar(light.index, light.to_numpy(), color="#edae49")
    ax.set_title("Day / night, 2016–21", fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)

    txt = fig.add_subplot(gs[4, :])
    txt.axis("off")
    hyp = hypotheses(acc_site[acc_site["year"].isin(years)], site, cfg["report"]["hypotheses"])
    body = "Hypotheses for field inspection, not conclusions:\n" + "\n".join(f"  • {h}" for h in hyp)
    body += f"\n\nCaveats: {NO_VOLUME}\n{SEVERITY_NOTE}\nSite boundaries come from a 500 m grid / 50 m junction clusters, " \
            "so a hotspot may continue into a neighbouring site. Patterns describe recorded incidents, not causes."
    txt.text(0, 1, body, fontsize=8.5, va="top", wrap=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(path) as pdf:
        pdf.savefig(fig)
    fig.savefig(path.with_suffix(".png"), dpi=110)
    plt.close(fig)


def plot_trend_drift(trend: pd.DataFrame, drift: pd.DataFrame, path: Path) -> None:
    """Accidents per year at each list's top-50 sites, and Source2's location-convention drift. Implements R4.8."""
    yrs = [c for c in trend.columns if str(c).isdigit()]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.4))
    for label in ["EB weighted excess", "Raw count 2016-19", "Raw count 2019", "EB weighted excess, 2019 only (post-hoc)"]:
        row = trend[trend["list"] == label]
        if len(row):
            colour, hatch = LIST_STYLE.get(label, ("#adb5bd", ""))
            axes[0].plot(yrs, row[yrs].to_numpy()[0], marker="o", color=colour, ls="--" if hatch else "-", label=label)
    axes[0].axvspan(3.5, 5.5, color="#e9ecef", zorder=0)
    axes[0].text(4.5, axes[0].get_ylim()[1] * 0.95, "test years", ha="center", fontsize=8)
    axes[0].set_ylabel("accidents at the list's 50 sites")
    axes[0].set_title("Top-50 sites built on 2016–19 peak in 2017–18", fontsize=10)
    axes[0].legend(frameon=False, fontsize=7)
    d = drift[drift["Source"] == "Source2"]
    axes[1].plot(d["year"].astype(str), d["share_on_top50_points"] * 100, marker="o", color="#00798c",
                 label="share on its 50 most-used points")
    axes[1].plot(d["year"].astype(str), d["share_at_early_points"] * 100, marker="s", color="#d1495b",
                 label="share at points used in 2016–17")
    axes[1].set_ylabel("% of Source2 records")
    axes[1].set_title("Source2 changed how it places accidents (2018→2019)", fontsize=10)
    axes[1].legend(frameon=False, fontsize=8)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)
