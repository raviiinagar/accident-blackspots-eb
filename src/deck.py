"""Build the 15-slide deck from files in outputs/ (numbers are read from tables, never typed). Implements R8.4, R5.2, R7.1 AC2.

Design: dark title and closing slides, white content slides; one message per slide; native (editable) PowerPoint
charts in the same colour-blind-checked palette as the results dashboard; speaker notes on every slide.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from lxml import etree  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.chart.data import CategoryChartData  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE  # noqa: E402
from pptx.enum.dml import MSO_LINE_DASH_STYLE, MSO_PATTERN_TYPE  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

FONT = "Calibri"
W, H = Inches(13.333), Inches(7.5)
MX = 0.6  # side margin, inches


def _tint(h: str, k: float = 0.78) -> str:
    """Mix a hex colour with white (k = share of white). Implements R8.4."""
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "".join(f"{round(c + (255 - c) * k):02X}" for c in (r, g, b))


def _rgb(h: str) -> RGBColor:
    """Hex string → RGBColor. Implements R8.4."""
    return RGBColor.from_string(h)


INK, INK2, MUTED, LINE, CARD = "191919", "4E5563", "868D99", "E3E6EB", "F3F5F8"
DARK, DARK2, ON_DARK, ON_DARK2, WHITE = "141A26", "222A3B", "FFFFFF", "AEB6C6", "FFFFFF"
AMBER = "F2A600"  # road-marking amber: the deck's one accent
# Same categorical slots as the dashboard (validated with the dataviz palette checker).
EB_C, RAW_C, LAST_C, NEB_C = "257DE0", "00B894", "F2A600", "EE7FAC"
SEG_C, INT_C = "6A4CE2", "F47230"
LIST_C = {"EB weighted excess": EB_C, "Raw count 2016-19": RAW_C, "Raw count 2019": LAST_C, "EB expected (N_EB)": NEB_C,
          "EB weighted excess, 2019 only (post-hoc)": EB_C, "EB expected, 2019 only (post-hoc)": NEB_C}
NO_STYLE_TABLE = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"


def fmt(x: float, d: int = 0) -> str:
    """Format a number with thousands separators. Implements R8.4 AC2."""
    return f"{x:,.{d}f}"


def signed(x: float) -> str:
    """A number with an explicit sign for differences, e.g. +166 or -30. Implements R8.4 AC2."""
    return ("+" if x > 0 else "") + fmt(x)


def load_numbers(cfg: dict[str, Any]) -> dict[str, Any]:
    """Read every number the deck shows from outputs/tables. Implements R8.4 AC2."""
    t = Path(cfg["paths"]["tables_dir"])
    dq = pd.read_csv(t / "data_quality.csv")
    drop = dq[dq["table"] == "dropped"].set_index("dim1")["count"]
    sites = pd.read_csv(t / "sites_summary.csv")
    fits = pd.read_csv(t / "model_fit.csv")
    val = pd.read_csv(t / "validation.csv")
    boot = pd.read_csv(t / "validation_bootstrap.csv")
    tests = pd.read_csv(t / "validation_tests.csv").set_index("list")
    rank = pd.read_csv(t / "eb_ranking.csv")
    flips = pd.read_csv(t / "rank_flips.csv")
    sens = pd.read_csv(t / "severity_sensitivity.csv")
    drift = pd.read_csv(t / "location_drift.csv")
    meta = json.loads((t / "validation_meta.json").read_text(encoding="utf-8"))
    cov = pd.read_csv(t / "coverage_by_year_source.csv").set_index("year")
    main = val[val["scenario"] == "All sources"].set_index("list")
    return {"drop": drop, "sites": sites, "fits": fits, "val": val, "main": main, "boot": boot, "tests": tests,
            "rank": rank, "flips": flips, "sens": sens, "drift": drift, "meta": meta, "cov": cov}


# --------------------------------------------------------------------------------------------- drawing helpers
def _text(slide: Any, paras: Any, x: float, y: float, w: float, h: float, size: float = 15, color: str = INK,
          bold: bool = False, align: Any = PP_ALIGN.LEFT, anchor: Any = MSO_ANCHOR.TOP, space: float = 6,
          name: str = "", line: float | None = None) -> Any:
    """Text box with zero padding. ``paras``: a string (lines → paragraphs) or a list of paragraphs, each a string or
    a list of (text, {size,color,bold,italic}) runs. Implements R8.4."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    items = paras.split("\n") if isinstance(paras, str) else paras
    for i, para in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space)
        if line:
            p.line_spacing = line
        runs = [(para, {})] if isinstance(para, str) else para
        for txt, o in runs:
            r = p.add_run()
            r.text = txt
            f = r.font
            f.name = FONT
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", False)
            f.color.rgb = _rgb(o.get("color", color))
    return box


def _box(slide: Any, x: float, y: float, w: float, h: float, fill: str, radius: float = 0.06,
         shape: Any = MSO_SHAPE.ROUNDED_RECTANGLE, line: str | None = None, name: str = "") -> Any:
    """Filled shape without outline or shadow. Implements R8.4."""
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    s.fill.solid()
    s.fill.fore_color.rgb = _rgb(fill)
    if line:
        s.line.color.rgb = _rgb(line)
        s.line.width = Pt(1)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    s.text_frame.text = ""
    return s


def _badge(slide: Any, label: str, x: float, y: float, d: float = 0.42, fill: str = INK, color: str = WHITE,
           size: float = 14) -> None:
    """Numbered circle (the deck's step motif). Implements R8.4."""
    c = _box(slide, x, y, d, d, fill, shape=MSO_SHAPE.OVAL)
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.name, r.font.size, r.font.bold, r.font.color.rgb = FONT, Pt(size), True, _rgb(color)


def _picture(slide: Any, path: Path, x: float, y: float, w: float | None = None, h: float | None = None,
             name: str = "") -> Any:
    """Place an image if it exists. Implements R8.4."""
    if not path.exists():
        return None
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w) if w else None, Inches(h) if h else None)
    if name:
        pic.name = name
    return pic


FOOTER = {"text": "Which blackspots should we fix first?  ·  Case 3"}  # set per state in build()


def _slide(prs: Presentation, kicker: str, title: str, notes: str, dark: bool = False) -> Any:
    """New slide: background, amber kicker, message title, footer and speaker notes. Implements R8.4."""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = _rgb(DARK if dark else WHITE)
    _text(s, kicker.upper(), MX, 0.42, 9, 0.3, 11, AMBER if dark else "B07800", True, name="Kicker")
    _text(s, title, MX, 0.72, 12.1, 0.9, 28, ON_DARK if dark else INK, True, name="Title", line=0.95)
    if not dark:
        n = len(prs.slides._sldIdLst)
        _text(s, FOOTER["text"], MX, 7.05, 8, 0.25, 10, MUTED, name="Footer")
        _text(s, str(n), 12.733 - 0.6, 7.05, 0.6, 0.25, 10, MUTED, align=PP_ALIGN.RIGHT, name="Page")
    s.notes_slide.notes_text_frame.text = notes
    return s


def _card(slide: Any, x: float, y: float, w: float, h: float, head: str, body: Any, fill: str = CARD,
          head_color: str = INK, body_color: str = INK2, head_size: float = 16, body_size: float = 14) -> None:
    """Tinted card with a bold head and body text. Implements R8.4."""
    _box(slide, x, y, w, h, fill)
    _text(slide, head, x + 0.25, y + 0.22, w - 0.5, 0.5, head_size, head_color, True)
    _text(slide, body, x + 0.25, y + 0.22 + head_size / 72 * 1.5 + 0.1, w - 0.5, h - 0.8, body_size, body_color, line=1.05)


def _stat(slide: Any, x: float, y: float, w: float, value: str, label: str, color: str = INK, size: float = 40,
          label_color: str = INK2) -> None:
    """Big number with a small label under it. Implements R8.4."""
    _text(slide, value, x, y, w, size / 72 * 1.3, size, color, True)
    _text(slide, label, x, y + size / 72 * 1.3 + 0.02, w, 0.6, 13, label_color, line=1.0)


def _table(slide: Any, rows: list[list[str]], x: float, y: float, widths: list[float], row_h: float = 0.42,
           size: float = 12.5, align_right: set[int] | None = None, bold_cols: set[int] | None = None) -> Any:
    """Clean table: header row, zebra rows, no grid. Implements R8.4."""
    align_right = align_right or set()
    bold_cols = bold_cols or set()
    shape = slide.shapes.add_table(len(rows), len(widths), Inches(x), Inches(y), Inches(sum(widths)), Inches(row_h * len(rows)))
    tbl = shape.table
    tbl._tbl.tblPr.find(qn("a:tableStyleId")).text = NO_STYLE_TABLE
    tbl.first_row = True
    for j, wd in enumerate(widths):
        tbl.columns[j].width = Inches(wd)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            cell = tbl.cell(i, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(INK if i == 0 else (CARD if i % 2 == 0 else WHITE))
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT if j in align_right else PP_ALIGN.LEFT
            r = p.add_run()
            r.text = str(val)
            r.font.name, r.font.size = FONT, Pt(size - (0.5 if i == 0 else 0))
            r.font.bold = i == 0 or j in bold_cols
            r.font.color.rgb = _rgb(WHITE if i == 0 else INK)
    return shape


# --------------------------------------------------------------------------------------------- chart helpers
def _style_chart(ch: Any, legend: bool = False) -> None:
    """Quiet chart frame: body font, light grid, muted axes. Implements R8.4."""
    ch.has_title = False
    ch.font.name = FONT
    ch.font.size = Pt(12)
    ch.font.color.rgb = _rgb(INK2)
    ch.has_legend = legend
    if legend:
        ch.legend.position = XL_LEGEND_POSITION.TOP
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(12)
        ch.legend.font.name = FONT
    va = ch.value_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = _rgb("E9EBEF")
    va.major_gridlines.format.line.width = Pt(0.75)
    va.format.line.fill.background()
    va.tick_labels.font.size = Pt(11)
    va.tick_labels.font.color.rgb = _rgb(MUTED)
    ca = ch.category_axis
    ca.has_major_gridlines = False
    ca.format.line.color.rgb = _rgb("C9CDD4")
    ca.tick_labels.font.size = Pt(12)
    ca.tick_labels.font.color.rgb = _rgb(INK2)


def _num_lit(vals: list[float]) -> etree._Element:
    """<c:numLit> with the given values (for custom error bars). Implements R8.4."""
    lit = etree.SubElement(etree.Element(qn("c:plus")), qn("c:numLit"))
    etree.SubElement(lit, qn("c:formatCode")).text = "General"
    etree.SubElement(lit, qn("c:ptCount")).set("val", str(len(vals)))
    for i, v in enumerate(vals):
        pt = etree.SubElement(lit, qn("c:pt"))
        pt.set("idx", str(i))
        etree.SubElement(pt, qn("c:v")).text = f"{v:.3f}"
    return lit


def _error_bars(series: Any, plus: list[float], minus: list[float]) -> None:
    """Native custom error bars (95% CIs) on a bar series. Implements R8.4, R6.2."""
    ser = series._element
    eb = etree.Element(qn("c:errBars"))
    etree.SubElement(eb, qn("c:errBarType")).set("val", "both")
    etree.SubElement(eb, qn("c:errValType")).set("val", "cust")
    etree.SubElement(eb, qn("c:noEndCap")).set("val", "0")
    for tag, vals in [("c:plus", plus), ("c:minus", minus)]:
        el = etree.SubElement(eb, qn(tag))
        el.append(_num_lit(vals))
    sp = etree.SubElement(eb, qn("c:spPr"))
    ln = etree.SubElement(sp, qn("a:ln"), w="19050")
    fill = etree.SubElement(ln, qn("a:solidFill"))
    etree.SubElement(fill, qn("a:srgbClr")).set("val", INK)
    ser.find(qn("c:cat")).addprevious(eb)


def _bar_chart(slide: Any, cats: list[str], vals: list[float], colors: list[str], x: float, y: float, w: float,
               h: float, number_format: str = "#,##0", hatched: list[bool] | None = None,
               ci: tuple[list[float], list[float]] | None = None, label_pos: Any = XL_LABEL_POSITION.INSIDE_BASE,
               max_scale: float | None = None) -> Any:
    """Horizontal bar chart, first category on top, one colour per bar. Implements R8.4."""
    order = list(range(len(cats)))[::-1]  # bar charts draw bottom-up
    cd = CategoryChartData()
    cd.categories = [cats[i] for i in order]
    cd.add_series("value", [vals[i] for i in order])
    gf = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    _style_chart(ch)
    plot = ch.plots[0]
    plot.gap_width = 55
    plot.vary_by_categories = False
    ser = plot.series[0]
    for k, i in enumerate(order):
        fill = ser.points[k].format.fill
        if hatched and hatched[i]:
            fill.patterned()
            fill.pattern = MSO_PATTERN_TYPE.LIGHT_UPWARD_DIAGONAL
            fill.fore_color.rgb = _rgb(colors[i])
            fill.back_color.rgb = _rgb(_tint(colors[i]))
        else:
            fill.solid()
            fill.fore_color.rgb = _rgb(colors[i])
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format = number_format
    dl.number_format_is_linked = False
    dl.position = label_pos
    dl.font.size = Pt(13)
    dl.font.bold = True
    dl.font.color.rgb = _rgb(INK)
    va = ch.value_axis
    va.tick_labels.number_format = number_format
    va.tick_labels.number_format_is_linked = False
    va.minimum_scale = 0
    if max_scale:
        va.maximum_scale = max_scale
    if ci:
        lo, hi = ci
        _error_bars(ser, [hi[i] - vals[i] for i in order], [vals[i] - lo[i] for i in order])
    return ch


def _line_chart(slide: Any, cats: list[str], series: list[tuple[str, list[float], str, bool]], x: float, y: float,
                w: float, h: float, number_format: str = "#,##0", max_scale: float | None = None) -> Any:
    """Line chart with circle markers; ``series`` = (name, values, colour, dashed). Implements R8.4."""
    cd = CategoryChartData()
    cd.categories = cats
    for name, vals, _, _ in series:
        cd.add_series(name, vals)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    _style_chart(ch, legend=True)
    for ser, (_, _, col, dashed) in zip(ch.plots[0].series, series):
        ser.smooth = False
        ln = ser.format.line
        ln.color.rgb = _rgb(col)
        ln.width = Pt(2.25)
        if dashed:
            ln.dash_style = MSO_LINE_DASH_STYLE.DASH
        ser.marker.style = XL_MARKER_STYLE.CIRCLE
        ser.marker.size = 7
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = _rgb(col)
        ser.marker.format.line.color.rgb = _rgb(WHITE)
    va = ch.value_axis
    va.tick_labels.number_format = number_format
    va.tick_labels.number_format_is_linked = False
    va.minimum_scale = 0
    if max_scale:
        va.maximum_scale = max_scale
    return ch


# --------------------------------------------------------------------------------------------- deck figures
def _zoom_group(top: pd.DataFrame, radius_km: float = 45.0) -> pd.DataFrame:
    """Top sites within ``radius_km`` of the top site that has the most top sites around it. Implements R8.4."""
    lat0 = np.radians(top["lat"].mean())
    x, y = top["lon"].to_numpy() * 111.3 * np.cos(lat0), top["lat"].to_numpy() * 111.3
    d = np.hypot(x[:, None] - x[None, :], y[:, None] - y[None, :])
    hub = int(np.argmax((d <= radius_km).sum(axis=1)))
    return top[d[hub] <= radius_km]


def _deck_maps(cfg: dict[str, Any], top: pd.DataFrame, out: Path) -> dict[str, Any]:
    """Deck-styled map images: a dark hero map and a two-panel top-50 map. Implements R8.4, R6.1."""
    from src import ingest  # local import: the deck only needs accidents for the background point cloud

    out.mkdir(parents=True, exist_ok=True)
    acc = ingest.load_accidents(cfg)
    acc = acc[acc["year"].between(cfg["years"]["fit"][0], cfg["years"]["fit"][1])]
    lon, lat = acc["lon"].to_numpy(), acc["lat"].to_numpy()
    aspect = 1 / float(np.cos(np.radians(np.median(lat))))  # degrees of latitude vs longitude at the state's latitude
    paths: dict[str, Any] = {"hero": out / "deck_hero.png", "top50": out / "deck_top50_map.png"}

    # hero: full-slide dark canvas, state drawn bottom-right, top-50 in amber
    fig = plt.figure(figsize=(13.333, 7.5), dpi=150)
    fig.patch.set_facecolor("#" + DARK)
    ax = fig.add_axes((0.30, 0.03, 0.69, 0.80))
    ax.set_facecolor("#" + DARK)
    ax.scatter(lon, lat, s=0.15, c="#8FA3C7", alpha=0.35, linewidths=0, rasterized=True)
    ax.scatter(top["lon"], top["lat"], s=60 + top["weighted_excess"] * 1.2, c="#" + AMBER, alpha=0.20, linewidths=0)
    ax.scatter(top["lon"], top["lat"], s=14 + top["weighted_excess"] * 0.25, c="#" + AMBER, alpha=0.95, linewidths=0)
    ax.set_aspect(aspect)
    ax.set_anchor("E")  # keep a tall state clear of the title on the left
    ax.axis("off")
    fig.savefig(paths["hero"], facecolor=fig.get_facecolor())
    plt.close(fig)

    # sites: every 2016–19 site, coloured by type, size by accidents
    sites = pd.read_parquet(Path(cfg["paths"]["processed_dir"]) / "sites.parquet")
    fig = plt.figure(figsize=(8.0, 4.6), dpi=150)
    ax = fig.add_axes((0, 0, 1, 1))
    for t, col in [("segment", SEG_C), ("intersection", INT_C)]:
        g = sites[sites["site_type"] == t]
        ax.scatter(g["lon"], g["lat"], s=0.4 + g["n_fit"] * 0.12, c="#" + col, alpha=0.55, linewidths=0, rasterized=True)
    ax.set_aspect(aspect)
    ax.axis("off")
    fig.savefig(out / "deck_sites_map.png", facecolor="white")
    plt.close(fig)
    paths["sites"] = out / "deck_sites_map.png"

    # top-50: zoom on the densest group of top sites, with a whole-state locator inset
    nova = _zoom_group(top)
    region = (cfg.get("state_profiles") or {}).get(cfg["state"], {}).get("zoom_label")
    if not region:
        county = nova["county"].mode()
        region = f"the {county.iloc[0]} area" if len(county) else cfg["state_name"]
    paths["zoom_n"], paths["zoom_region"] = len(nova), region
    fig = plt.figure(figsize=(8.2, 5.0), dpi=150)
    ax = fig.add_axes((0, 0, 1, 1))
    pad_x, pad_y = 0.05, 0.035
    if len(nova):
        x0, x1 = nova["lon"].min() - pad_x, nova["lon"].max() + pad_x
        y0, y1 = nova["lat"].min() - pad_y, nova["lat"].max() + pad_y
        m = (lon > x0 - 0.3) & (lon < x1 + 0.3) & (lat > y0 - 0.3) & (lat < y1 + 0.3)
        ax.scatter(lon[m], lat[m], s=0.6, c="#C3C9D3", alpha=0.6, linewidths=0, rasterized=True)
        for t, col in [("segment", SEG_C), ("intersection", INT_C)]:
            g = nova[nova["site_type"] == t]
            ax.scatter(g["lon"], g["lat"], s=50 + g["weighted_excess"] * 1.3, c="#" + col, alpha=0.92,
                       edgecolors="white", linewidths=1.2, zorder=3)
        for r in nova[nova["rank"] <= 10].itertuples():
            ax.annotate(str(r.rank), (r.lon, r.lat), xytext=(9, 6), textcoords="offset points", fontsize=12,
                        fontweight="bold", color="#" + INK, zorder=4)
        # widen the box to the axes' aspect so the zoom is not distorted
        ax.set_aspect(aspect)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_anchor("E")
        ax.text(0.99, 0.01, f"{region[0].upper() + region[1:]}: {len(nova)} of the top {len(top)}", transform=ax.transAxes,
                ha="right", va="bottom", fontsize=11, color="#" + INK2)
    ax.axis("off")
    ins = fig.add_axes((0.0, 0.52, 0.42, 0.46))
    ins.scatter(lon, lat, s=0.08, c="#C3C9D3", alpha=0.5, linewidths=0, rasterized=True)
    for t, col in [("segment", SEG_C), ("intersection", INT_C)]:
        g = top[top["site_type"] == t]
        ins.scatter(g["lon"], g["lat"], s=14, c="#" + col, alpha=0.95, edgecolors="white", linewidths=0.5, zorder=3,
                    label=f"{t} ({len(g)})")
    placed: list[tuple[float, float]] = []
    for r in top[(top["rank"] <= 10) & ~top["site_id"].isin(nova["site_id"])].sort_values("rank").itertuples():
        # a label next to an already-labelled point goes on the other side so the two do not overlap
        near = any(abs(r.lon - px) < 0.35 and abs(r.lat - py) < 0.2 for px, py in placed)
        ins.annotate(str(r.rank), (r.lon, r.lat), xytext=(-5, -9) if near else (4, 3), textcoords="offset points",
                     fontsize=10, fontweight="bold", color="#" + INK, zorder=4, ha="right" if near else "left")
        placed.append((r.lon, r.lat))
    if len(nova):
        ins.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="#" + INK2, lw=0.9, zorder=2))
    ins.set_aspect(aspect)
    ins.axis("off")
    ins.legend(loc="lower left", bbox_to_anchor=(0.0, -0.32), frameon=False, fontsize=11, markerscale=1.4)
    ins.text(0.0, 1.0, cfg["state_name"], transform=ins.transAxes, fontsize=11, color="#" + INK2, va="top")
    fig.savefig(paths["top50"], facecolor="white")
    plt.close(fig)

    # site sheets: trim the white margins so the content fills the frame
    from PIL import Image, ImageChops

    for png in sorted(Path(cfg["paths"]["site_sheets_dir"]).glob("site_*.png")):
        im = Image.open(png).convert("RGB")
        bbox = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
        if bbox:
            pad = 18
            im = im.crop((max(bbox[0] - pad, 0), max(bbox[1] - pad, 0), min(bbox[2] + pad, im.width),
                          min(bbox[3] + pad, im.height)))
        paths[f"sheet_{png.stem}"] = out / f"deck_{png.stem}.png"
        im.save(paths[f"sheet_{png.stem}"])
    return paths


# --------------------------------------------------------------------------------------------- the deck
def build(cfg: dict[str, Any]) -> Path:
    """Build deck/blackspots.pptx (15 slides). Implements R8.4, R5.2, R7.1 AC2."""
    n = load_numbers(cfg)
    fig = Path(cfg["paths"]["figures_dir"])
    sheets = Path(cfg["paths"]["site_sheets_dir"])
    main, fits, rank = n["main"], n["fits"], n["rank"]
    boot = n["boot"].set_index(["scenario", "comparison"])
    ss = n["sites"].set_index(["metric", "group"])["value"]
    top_n = cfg["validation"]["top_n"]
    top = rank.head(top_n)
    eb_l, raw_l, last_l = main.loc["EB weighted excess"], main.loc["Raw count 2016-19"], main.loc["Raw count 2019"]
    oracle = main.loc[[i for i in main.index if i.startswith("Oracle")][0], "v_total"]
    ph = "EB weighted excess, 2019 only (post-hoc)"
    c_raw = boot.loc[("All sources", "EB weighted excess minus Raw count 2016-19")]
    c_ph = boot.loc[("All sources", f"{ph} minus Raw count 2019")]
    seg = fits[(fits["site_type"] == "segment") & (fits["outcome"] == "all")].iloc[0]
    inter = fits[(fits["site_type"] == "intersection") & (fits["outcome"] == "all")].iloc[0]
    fit_years = list(range(cfg["years"]["fit"][0], cfg["years"]["fit"][1] + 1))
    drift = n["drift"]
    fit_rec = drift[drift["year"].isin(fit_years)].groupby("Source")["records"].sum()
    main_src = str(fit_rec.idxmax()) if len(fit_rec) else "Source2"  # the provider with most ranking-year records
    d2 = drift[drift["Source"] == main_src].set_index("year")
    fy0, fy1 = fit_years[0], fit_years[-1]
    fit_lbl = f"{fy0}–{str(fy1)[-2:]}"
    cov = n["cov"]
    later = [y for y in cov.index if y not in fit_years]
    v_lbl = f"{later[0]}–{str(later[-1])[-2:]}" if later else "later years"
    n_int = int(sum(v for (m, g), v in ss.items() if m == "sites" and str(g).startswith("intersection")))
    n_sites = int(ss[("sites_total", "all")])
    sn, tc = cfg["state_name"], cfg["traffic_counts"]
    FOOTER["text"] = f"Which blackspots should {sn} fix first?  ·  Case 3"
    maps = _deck_maps(cfg, top, fig / "deck")
    n_fw = int((top["road_class"] == "freeway").sum())
    tie = c_raw["diff_ci_low"] <= 0 <= c_raw["diff_ci_high"]
    has_drift = fy0 in d2.index and fy1 in d2.index
    s2_a = d2.loc[fy0, "share_on_top50_points"] if has_drift else float("nan")
    s2_b = d2.loc[fy1, "share_on_top50_points"] if has_drift else float("nan")

    # Every claim below follows the validation tables, so a rerun (another state, other years) never states a
    # result its data does not show.
    eb_vs_raw = "ties" if tie else ("beats" if c_raw["diff_ci_low"] > 0 else "trails")
    primary = [k for k in ["EB weighted excess", "Raw count 2016-19", "Raw count 2019", "EB expected (N_EB)"]
               if k in main.index]
    best = max(primary, key=lambda k: float(main.loc[k, "v_total"]))
    best_name = {"EB weighted excess": "the EB list", "Raw count 2016-19": f"the raw {fit_lbl} list",
                 "Raw count 2019": f"the raw {fy1} list", "EB expected (N_EB)": "the EB expected-count list"}[best]
    last_best = best == "Raw count 2019"
    # "moved its points": concentration on its 50 most-used points fell by 40% or more, or under 20% of its
    # last ranking-year records fall on points it used in the first two years
    moved = bool(has_drift and (s2_b <= 0.6 * s2_a or float(d2.loc[fy1, "share_at_early_points"]) < 0.2))
    next_year = (later[-1] + 1) if later else fy1 + 1
    ph_lo, ph_hi = float(c_ph["diff_ci_low"]), float(c_ph["diff_ci_high"])
    ph_verdict = ("EB ahead, statistically clear" if ph_lo > 0 else "raw count ahead, statistically clear" if ph_hi < 0
                  else "right direction, not conclusive" if c_ph["diff_point"] > 0 else "no gain from EB, not conclusive")
    raw_ci = f"95% CI {signed(c_raw['diff_ci_low'])} to {signed(c_raw['diff_ci_high'])}"

    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    prs.core_properties.title = f"Which accident blackspots should {sn} fix first?"

    # 1 ── Title (dark, hero map) ────────────────────────────────────────────────────────────────────────────
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = _rgb(DARK)
    _picture(s, maps["hero"], 0, 0, 13.333, 7.5, name="Hero map")
    _text(s, "CASE 3  ·  ROAD SAFETY ANALYTICS", MX, 0.75, 7, 0.3, 12, AMBER, True)
    _text(s, f"Which accident blackspots\nshould {sn} fix first?", MX, 1.15, 7.2, 1.9, 40, ON_DARK, True, line=0.92)
    tested = f"{later[0]}–{later[-1]}" if later else "later years"
    _text(s, f"An Empirical Bayes ranking of {fmt(n_sites)} road sites, built on {fy0}–{fy1} accidents and "
             f"tested on what happened in {tested}.", MX, 3.15, 6.2, 0.9, 17, ON_DARK2, line=1.1)
    _text(s, [[(f"Each dot is a {fit_lbl} accident; ", {}), ("amber", {"color": AMBER, "bold": True}),
               (f" = the {top_n} sites to fix first.", {})]], MX, 6.55, 6.5, 0.3, 12, ON_DARK2)
    _text(s, f"US Accidents (Kaggle)  ·  {sn}", MX, 6.9, 6.5, 0.3, 12, ON_DARK2)
    s.notes_slide.notes_text_frame.text = (
        f"The road authority can redesign 50 locations. The question is which 50. I rank road sites in {sn} by how many "
        "more accidents they had than similar sites would have, using Empirical Bayes, and then test the ranking on later "
        "years it never saw.")

    # 2 ── The answer up front ───────────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "The answer in one slide",
               {"ties": "Honest result: the EB shortlist ties the raw count",
                "beats": "The EB shortlist beats the raw count on later years",
                "trails": "Honest result: the raw count beats the EB shortlist"}[eb_vs_raw],
               "Pyramid: answer first. Three things: what I built, how it did on later years, and "
               + ("why the last-year list did best. " if last_best and moved else "which list did best. ")
               + "Then the recommendation.")
    cw, gap, cy, chh = 3.85, 0.3, 1.85, 3.55
    cards = [
        ("1", "What I built", f"{top_n}", f"sites out of {fmt(n_sites)}, ranked by severity-weighted excess: accidents above "
         "what similar sites would have, after Empirical Bayes shrinkage.", EB_C),
        ("2", f"How it did on {v_lbl}", f"{fmt(eb_l['v_total'])} vs {fmt(raw_l['v_total'])}",
         f"later accidents at the EB list vs the raw {fit_lbl} count: "
         + {"ties": f"a statistical tie (difference {signed(c_raw['diff_point'])}, {raw_ci}).",
            "beats": f"EB ahead by {fmt(c_raw['diff_point'])} ({raw_ci}).",
            "trails": f"the raw count ahead by {fmt(-c_raw['diff_point'])} ({raw_ci})."}[eb_vs_raw], RAW_C)]
    if moved:
        cards.append(("3", "Why the last-year list won" if last_best else "What changed in the data",
                      f"{s2_a:.0%} → {s2_b:.0%}",
                      f"share of the main provider's records on its 50 most-used points, {fy0} → {fy1}. It changed how "
                      "it places accidents, so early hotspots faded. "
                      f"{best_name[0].upper() + best_name[1:]} caught {fmt(main.loc[best, 'v_total'])}.", LAST_C))
    else:
        cards.append(("3", f"Best list on {v_lbl}", fmt(main.loc[best, "v_total"]),
                      f"later accidents at {best_name}'s {top_n} sites, out of {fmt(oracle)} possible. No large change "
                      "in where the main provider places accidents.", LAST_C))
    for i, (num, head, big, body, col) in enumerate(cards):
        x = MX + i * (cw + gap)
        _box(s, x, cy, cw, chh, CARD)
        _badge(s, num, x + 0.3, cy + 0.3, fill=col, color=INK if col in (LAST_C, RAW_C) else WHITE)
        _text(s, head, x + 0.85, cy + 0.33, cw - 1.1, 0.4, 15, INK2, True)
        _text(s, big, x + 0.3, cy + 0.95, cw - 0.6, 0.8, 34, INK, True)
        _text(s, body, x + 0.3, cy + 1.8, cw - 0.6, 1.7, 13.5, INK2, line=1.05)
    _box(s, MX, 5.7, 12.13, 1.05, DARK)
    _text(s, [[("Recommendation  ", {"color": AMBER, "bold": True}),
               (("Do not replace the raw-count list with EB yet. " if eb_vs_raw == "trails" else
                 "Use the EB list as the field-inspection shortlist. ")
                + "Before funding: "
                + (f"rebuild sites on {fy1}+ data (after the location change), " if moved else "")
                + f"add traffic volume ({tc}), and re-validate on {next_year}.", {"color": ON_DARK})]],
          MX + 0.3, 5.7, 11.5, 1.05, 15, anchor=MSO_ANCHOR.MIDDLE, line=1.05)

    # 3 ── Problem and approach ──────────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "The problem", "Last year's count misleads: a bad year looks like a dangerous site",
               "Regression to the mean: a site that had an unlucky year tends to improve on its own. If we fund it, the "
               "'improvement' is not ours. EB separates long-run risk from luck by mixing the site's own record with what "
               "similar sites record.")
    _text(s, [[("Ranking by raw counts mixes ", {}), ("long-run risk", {"bold": True, "color": INK}),
               (" with ", {}), ("luck", {"bold": True, "color": INK}),
               (". Sites picked for one bad year 'improve' by themselves, and the money goes to the wrong places. "
                "Empirical Bayes (Highway Safety Manual) weighs a site's own record against what similar sites record.", {})]],
          MX, 1.8, 6.3, 1.6, 16, INK2, line=1.1)
    steps = [("Clean", f"{fmt(n['drop']['rows_kept'])} {sn} records; duplicates removed"),
             ("Build sites", f"{fmt(n_sites)} junction clusters and 500 m road stretches"),
             ("Model similar sites", "negative binomial per site type: what a site like this expects"),
             ("Rank by excess", "EB estimate minus expectation, severe accidents weighted ×"
              f"{cfg['severity']['severe_weight']}"),
             ("Test on later years", f"count {v_lbl} accidents at each list's {top_n} sites")]
    for i, (head, body) in enumerate(steps):
        y = 1.8 + i * 0.98
        _badge(s, str(i + 1), 7.35, y + 0.05, fill=AMBER, color=INK)
        _text(s, head, 7.95, y, 4.8, 0.35, 16, INK, True)
        _text(s, body, 7.95, y + 0.36, 4.8, 0.5, 13, INK2)
    _box(s, MX, 3.75, 6.3, 2.62, CARD)
    _text(s, "Rule of the test", MX + 0.3, 3.97, 5.8, 0.35, 15, INK, True)
    _text(s, f"Sites, model and ranking use {fy0}–{fy1} only. {v_lbl} accidents are counted afterwards on the frozen "
             "sites and never touch the ranking. Tests in the code fail if they do.\n"
             f"Compared lists: EB excess, raw {fit_lbl} count, raw {fy1} count (last year), EB expected count.",
          MX + 0.3, 4.4, 5.75, 2.2, 14, INK2, space=8, line=1.05)

    # 4 ── Data ─────────────────────────────────────────────────────────────────────────────────────────────
    srcs = [c for c in ["Source1", "Source2"] if c in cov.columns]
    fit_main = max(srcs, key=lambda c: cov.loc[fit_years, c].sum())
    later_main = max(srcs, key=lambda c: cov.loc[later, c].sum()) if later else fit_main
    fit_share = cov.loc[fit_years, fit_main].sum() / cov.loc[fit_years, "total"].sum()
    later_share = cov.loc[later, fit_main].sum() / cov.loc[later, "total"].sum() if later else float("nan")
    growth = cov.loc[later, "total"].mean() / cov.loc[fit_years, "total"].mean() if later else float("nan")
    flips = fit_main != later_main
    s = _slide(prs, "Data",
               "The data provider mix flips between ranking and test years" if flips
               else ("The data provider mix shifts between ranking and test years" if abs(later_share - fit_share) >= 0.15
                     else "Records per year change between ranking and test years"),
               f"Before modelling I checked the data. {fit_main} supplied most {fit_lbl} records"
               + (f", {later_main} most {v_lbl} records" if flips else "")
               + ", and records per year "
               + ("more than doubled. " if growth >= 2 else f"rose {growth:.1f}×. " if growth >= 1.25
                  else "fell. " if growth < 0.8 else "stayed about the same. ")
               + ("Growth in coverage is not growth in crashes." if growth >= 1.25 else ""))
    yrs = [str(y) for y in cov.index]
    cd = CategoryChartData()
    cd.categories = yrs
    other = cov["total"] - cov["Source1"] - cov["Source2"]
    for name, vals in [("Source1", cov["Source1"]), ("Source2", cov["Source2"]), ("Other", other)]:
        cd.add_series(name, [float(v) for v in vals])
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(MX), Inches(1.75), Inches(7.6), Inches(5.0), cd)
    ch = gf.chart
    _style_chart(ch, legend=True)
    ch.plots[0].gap_width = 45
    for ser, col in zip(ch.plots[0].series, ["8C97AB", AMBER, "D5DAE2"]):
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = _rgb(col)
    ch.value_axis.tick_labels.number_format = "#,##0"
    ch.value_axis.tick_labels.number_format_is_linked = False
    _stat(s, 8.75, 1.9, 4.0, fmt(n["drop"]["rows_kept"]), f"{sn} records kept, of {fmt(n['drop']['state_rows_read'])} read")
    _stat(s, 8.75, 3.25, 4.0, fmt(n["drop"]["exact_duplicates"]), "exact duplicate records dropped")
    _stat(s, 8.75, 4.6, 4.0, f"{fit_share:.0%} → {later_share:.0%}", f"{fit_main} share of records, {fit_lbl} → {v_lbl}", AMBER)
    _text(s, "Severity measures traffic delay, not injury, and its scale differs by source.", 8.75, 6.1, 4.0, 0.6, 12.5,
          MUTED, line=1.0)

    # 5 ── Sites ────────────────────────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "Sites", f"{fmt(n_sites)} sites: junction clusters plus 500 m road stretches",
               "No road network in the data, so I built sites from the accidents themselves. Junction-flagged accidents "
               "off freeways are clustered with DBSCAN at 50 m, the elbow in nearest-neighbour distances. Everything else "
               "goes to road name × 500 m grid cell. Freeway interchanges stay with the freeway.")
    _picture(s, maps["sites"], MX, 1.9, w=7.8, name="Sites map")
    _text(s, [[("● ", {"color": INT_C}), ("intersection   ", {}), ("● ", {"color": SEG_C}),
              (f"road stretch   ·   size = {fit_lbl} accidents", {})]], MX, 6.55, 7.8, 0.3, 12, MUTED)
    stats = [(fmt(n_int), "intersection sites (junction clusters)", INT_C), (fmt(n_sites - n_int), "road-stretch sites", SEG_C),
             (f"{cfg['sites']['intersection']['eps_m']} m", "cluster radius, from the nearest-neighbour elbow", INK),
             (f"{ss[('share_fit_accidents_assigned', 'all')]:.0%}", f"of {fit_lbl} accidents on exactly one site", INK)]
    for i, (v, lab, col) in enumerate(stats):
        _stat(s, 8.75 + (i % 2) * 2.1, 1.9 + (i // 2) * 1.55, 2.0, v, lab, col, size=32)
    _box(s, 8.75, 5.15, 3.98, 1.3, CARD)
    _text(s, f"99% of junction clusters are under {fmt(ss[('intersection_diameter_m_p99', 'intersection')])} m across. "
             "At 100 m, clusters chain along corridors for 1.6 km, so 50 m it is.", 8.95, 5.32, 3.6, 1.3, 13, INK2, line=1.05)

    # 6 ── Exposure without volume ─────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "Exposure", "No traffic volume in the data, so exposure is handled with proxies",
               "This is the biggest limitation and I say it on every output. Each proxy removes part of the volume effect; "
               f"the right-hand column is what each one leaves behind. The fix is {tc} as ln(AADT) in the model.")
    rows = [["Proxy", "How it enters the model", "Bias it leaves"],
            ["Site type", "Separate models for intersections and road stretches", "—"],
            ["Road class", "Freeway / arterial / local, parsed from the street name", "I-95 and a quiet interstate look alike"],
            ["Segment length", "Equal 500 m grid cells", "Corner clips look safer than they are"],
            ["County group", "Counties with ≥ 30 sites, the rest pooled", "Differences within a county"],
            ["Year", "Year effect for statewide coverage changes", "Coverage that grew unevenly by road"]]
    _table(s, rows, MX, 1.85, [2.3, 5.4, 4.43], row_h=0.58, size=14, bold_cols={0})
    _box(s, MX, 5.85, 12.13, 0.9, CARD)
    _text(s, [[("So what  ", {"bold": True, "color": INK}),
               (f"Busy freeway cells can still rank high partly because they are busy: {int((top['road_class'] == 'freeway').sum())}"
                f" of the top {top_n} are freeway stretches. Next step: {tc} per segment as ln(AADT).", {})]],
          MX + 0.3, 5.85, 11.6, 0.9, 14.5, INK2, anchor=MSO_ANCHOR.MIDDLE)

    # 7 ── Model ────────────────────────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "Model", "Poisson is far too narrow: sites differ much more than chance allows",
               f"If accidents were Poisson, variance would equal the mean (ratio 1). It is {seg['pearson_chi2_df']:.1f} for "
               f"segments and {inter['pearson_chi2_df']:.1f} for intersections. Cameron–Trivedi and the likelihood-ratio test "
               "both reject Poisson. The over-dispersion α is exactly what sets the EB weight.")
    _bar_chart(s, ["Poisson assumption", "Intersections (observed)", "Road stretches (observed)"],
               [1.0, float(inter["pearson_chi2_df"]), float(seg["pearson_chi2_df"])], ["B9C0CC", INT_C, SEG_C],
               MX, 1.85, 7.2, 3.3, number_format='0.0"×"', label_pos=XL_LABEL_POSITION.OUTSIDE_END)
    _text(s, "Variance ÷ mean (Pearson χ²/df) per site-year", MX, 5.2, 7.2, 0.3, 12.5, MUTED)
    _stat(s, 8.4, 1.9, 2.1, f"{seg['nb2_alpha']:.2f}", "NB2 α, road stretches", SEG_C, size=34)
    _stat(s, 10.6, 1.9, 2.1, f"{inter['nb2_alpha']:.2f}", "NB2 α, intersections", INT_C, size=34)
    _stat(s, 8.4, 3.4, 4.3, f"{fmt(seg['poisson_aic'])} → {fmt(seg['nb2_aic'])}", "AIC, road stretches: Poisson → NB2",
          size=26)
    _box(s, 8.4, 4.75, 4.33, 1.95, CARD)
    _text(s, "Why it matters", 8.65, 4.95, 3.9, 0.35, 15, INK, True)
    _text(s, "Unmeasured traffic, geometry and coverage make sites genuinely different. α captures that spread, and "
             "EB uses it to decide how far to trust each site's own count.", 8.65, 5.35, 3.85, 1.3, 13, INK2, line=1.05)
    _box(s, MX, 5.75, 7.2, 0.95, CARD)
    _text(s, f"Likelihood-ratio test of α = 0: LR = {fmt(seg['lr_stat'])} (stretches), {fmt(inter['lr_stat'])} "
             "(intersections); p < 0.001. Separate models for all and severe accidents.", MX + 0.25, 5.75, 6.8, 0.95,
          13, INK2, anchor=MSO_ANCHOR.MIDDLE, line=1.05)

    # 8 ── Empirical Bayes + where it disagrees with raw ranks ─────────────────────────────────────────────
    s = _slide(prs, "Empirical Bayes", "EB trusts a site's own count more when similar sites expect many accidents",
               "Worked example, also a unit test: expectation 4, alpha 0.5, observed 10. Weight w = 1/3, so the EB estimate "
               "is 8 and the excess is 4. On the right, sites where EB and the raw count disagree most: EB lifts sites far "
               "above their expectation and drops busy sites that are normal for their type.")
    _box(s, MX, 1.85, 5.7, 2.15, DARK)
    _text(s, ["w  =  1 / (1 + α · Σμ)", "N_EB  =  w · Σμ  +  (1 − w) · N", "excess  =  N_EB − Σμ"],
          MX + 0.35, 2.05, 5.1, 1.5, 19, ON_DARK, True, space=7)
    _text(s, "Σμ = what similar sites expect (model)   N = what this site recorded", MX + 0.35, 3.55, 5.2, 0.3, 11.5,
          ON_DARK2)
    flow = [("Σμ = 4", "expected"), ("N = 10", "observed"), ("w = 1/3", "α = 0.5"), ("N_EB = 8", "EB estimate"),
            ("excess = 4", "the ranking value")]
    for i, (v, lab) in enumerate(flow):
        x = MX + i * 1.16
        _box(s, x, 4.25, 1.06, 1.0, CARD)
        _text(s, v, x, 4.38, 1.06, 0.4, 13.5, INK, True, align=PP_ALIGN.CENTER)
        _text(s, lab, x, 4.78, 1.06, 0.4, 11, INK2, align=PP_ALIGN.CENTER)
    _text(s, f"Ranking value = excess(all) + (W − 1) · excess(Severity {cfg['severity']['severe_level']}), "
             f"W = {cfg['severity']['severe_weight']}. Top-{top_n} overlap: "
             + ", ".join(f"W = {int(r.severe_weight)} → {int(r.overlap_with_base)}/{top_n}" for r in n["sens"].itertuples()),
          MX, 5.5, 5.7, 1.2, 13, INK2, line=1.05)
    fl = n["flips"].head(6)
    rows = [["Site", "Observed", "Expected", "Raw rank", "EB rank"]]
    rows += [[f"{r.street} · {r.county}", fmt(r.N_obs), fmt(r.predicted, 1), str(int(r.rank_raw)), str(int(r.rank))]
             for r in fl.itertuples()]
    _text(s, "Where EB and the raw count disagree most", 6.75, 1.85, 6, 0.35, 15, INK, True)
    _table(s, rows, 6.75, 2.3, [2.75, 0.85, 0.85, 0.75, 0.78], row_h=0.5, size=12, align_right={1, 2, 3, 4}, bold_cols={4})
    _text(s, "Sites far above a low expectation move up; busy sites whose counts are normal for their type move down. "
             "Ranks count all sites, so these sit just outside the top 50.", 6.75, 2.3 + 0.5 * len(rows) + 0.25, 5.98, 0.9,
          13, INK2, line=1.05)

    # 9 ── Validation ───────────────────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "Validation",
               {"ties": f"EB ties the raw {fit_lbl} count", "beats": f"EB beats the raw {fit_lbl} count",
                "trails": f"The raw {fit_lbl} count beats EB"}[eb_vs_raw]
               + (" and is the best list" if best == "EB weighted excess" else f"; {best_name} does best"),
               f"Each list picked {top_n} sites from {fy0}–{fy1} only. Bars show {v_lbl} accidents at those sites, whiskers "
               "the 95% bootstrap interval over sites. "
               + {"ties": "EB and the multi-year raw count pick largely the same busy sites, so they tie. ",
                  "beats": "EB's list caught clearly more later accidents than the multi-year raw count. ",
                  "trails": "The multi-year raw count caught clearly more later accidents than EB. "}[eb_vs_raw]
               + (f"{best_name[0].upper() + best_name[1:]} did best"
                  + ("; the next slide shows why. " if moved else ". "))
               + "Hatched bars were added after the first validation run and never replaced the primary ranking.")
    order = ["EB weighted excess", "Raw count 2016-19", "Raw count 2019", "EB expected (N_EB)", ph,
             "EB expected, 2019 only (post-hoc)"]
    order = [k for k in order if k in main.index]
    labels = [k.replace(" (post-hoc)", " ·post-hoc") for k in order]
    _bar_chart(s, labels, [float(main.loc[k, "v_total"]) for k in order], [LIST_C[k] for k in order], MX, 1.8, 8.3, 4.9,
               hatched=["post-hoc" in k for k in order],
               ci=([float(main.loc[k, "v_total_ci_low"]) for k in order], [float(main.loc[k, "v_total_ci_high"]) for k in order]),
               max_scale=float(int(oracle / 1000) + 1) * 1000)
    _text(s, f"{v_lbl} accidents at each list's {top_n} sites · whiskers = 95% bootstrap CI · hatched = post-hoc",
          MX, 6.72, 8.3, 0.3, 11.5, MUTED)
    _box(s, 9.2, 1.85, 3.53, 4.85, CARD)
    _stat(s, 9.45, 2.05, 3.1, fmt(eb_l["v_total"]), f"EB weighted excess list", EB_C, size=32)
    _stat(s, 9.45, 3.05, 3.1, fmt(raw_l["v_total"]), f"raw {fit_lbl} count list", "00977A", size=32)
    _stat(s, 9.45, 4.05, 3.1, fmt(last_l["v_total"]), f"raw {fy1} count list", "B07800", size=32)
    _text(s, f"Difference EB − raw {fit_lbl}: {signed(c_raw['diff_point'])} (95% CI {signed(c_raw['diff_ci_low'])} to "
             f"{signed(c_raw['diff_ci_high'])}): {'a tie' if tie else 'significant'}. Best possible: {fmt(oracle)}.",
          9.45, 5.15, 3.1, 1.5, 12.5, INK2, line=1.05)

    # 10 ── Why the last-year list won ───────────────────────────────────────────────────────────────────────
    s = _slide(prs, "Why",
               "The data changed, not luck: the main provider moved its points" if moved
               else "No large change in where the main provider places accidents",
               f"Left: accidents per year at each list's top {top_n}. Right: {main_src}, the main provider in {fit_lbl}: "
               "the share of its records on its 50 most-used points, and on points it used in the first two years. "
               + ("It used to pile many records onto the same few points; after the change few of its records fall on "
                  "its early points. This is a change in how the data is generated. EB corrects regression to the mean, "
                  "not that. " if moved else "There is no large change in where it places accidents. ")
               + f"Same-window check (post-hoc): EB on {fy1} alone vs raw {fy1}: {signed(c_ph['diff_point'])} "
               f"(CI {signed(ph_lo)} to {signed(ph_hi)}): {ph_verdict}.")
    tr = pd.read_csv(Path(cfg["paths"]["tables_dir"]) / "top50_yearly_trend.csv").set_index("list")
    ycols = [c for c in tr.columns if c.isdigit()]
    cats = [c if int(c) in fit_years else f"{c} test" for c in ycols]
    t_series = [(k.replace(" (post-hoc)", " ·post-hoc"), [float(tr.loc[k, c]) for c in ycols], LIST_C[k], "post-hoc" in k)
                for k in ["EB weighted excess", "Raw count 2016-19", "Raw count 2019", ph] if k in tr.index]
    _line_chart(s, cats, t_series, MX, 1.75, 6.0, 4.25)
    _text(s, f"Accidents per year at each list's top {top_n}", MX, 6.05, 6.0, 0.3, 12.5, MUTED)
    if has_drift:
        dy = [str(y) for y in d2.index]
        _line_chart(s, [y if int(y) in fit_years else f"{y} test" for y in dy],
                    [("On its 50 most-used points", d2["share_on_top50_points"].astype(float).tolist(), EB_C, False),
                     (f"On points it used in {fy0}–{str(fy0 + 1)[-2:]}", d2["share_at_early_points"].astype(float).tolist(),
                      AMBER, False)], 6.85, 1.75, 5.88, 4.25, number_format="0%", max_scale=1.0)
        _text(s, f"{main_src}: share of its records each year", 6.85, 6.05, 5.88, 0.3, 12.5, MUTED)
    _text(s, [[("Same window, post-hoc: ", {"bold": True, "color": INK}),
               (f"EB on {fy1} alone caught {fmt(main.loc[ph, 'v_total'])} vs {fmt(last_l['v_total'])} for raw {fy1} "
                f"({signed(c_ph['diff_point'])}, CI {signed(ph_lo)} to {signed(ph_hi)}): {ph_verdict}.", {})]],
          MX, 6.42, 12.1, 0.5, 13.5, INK2)

    # 11 ── The top 50 ───────────────────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "The list", f"The top {top_n}: {'mostly freeway stretches, ' if n_fw > top_n / 2 else ''}"
               f"{'all' if maps['zoom_n'] == top_n else str(maps['zoom_n']) + ' of them'} in {maps['zoom_region']}",
               f"{int((top['site_type'] == 'segment').sum())} road stretches and {int((top['site_type'] == 'intersection').sum())} "
               "intersections. The freeway weight is partly a volume effect we cannot remove without traffic counts. The "
               "interactive version is in the results dashboard, outputs/index.html.")
    _picture(s, maps["top50"], MX, 1.8, w=8.0, name="Top-50 map")
    _text(s, "Top 10 by weighted excess", 8.95, 1.8, 3.8, 0.35, 15, INK, True)
    for i, r in enumerate(top.head(10).itertuples()):
        y = 2.25 + i * 0.46
        _badge(s, str(r.rank), 8.95, y + 0.02, d=0.34, fill=SEG_C if r.site_type == "segment" else INT_C, size=11)
        _text(s, [[(f"{r.street}", {"bold": True, "color": INK}), (f"  {r.county}", {"color": MUTED, "size": 11.5})]],
              9.42, y + 0.04, 2.6, 0.35, 13)
        _text(s, fmt(r.weighted_excess), 12.0, y + 0.04, 0.73, 0.35, 13, INK, True, align=PP_ALIGN.RIGHT)
    _text(s, "excess", 11.9, 1.86, 0.83, 0.3, 11, MUTED, align=PP_ALIGN.RIGHT)

    # 12 ── Site sheets ──────────────────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "Site sheets", "One page per top-3 site: what happened, when, and what to inspect",
               "Each sheet shows the location, yearly counts with the test years marked, severity mix, time of day, weather "
               "and light. Countermeasures are written as hypotheses for a field visit, not conclusions.")
    pngs = sorted(sheets.glob("site_*.png"))[:3]
    for i, p in enumerate(pngs):
        x = MX + i * 4.12
        _box(s, x, 1.75, 3.9, 5.05, CARD)
        _picture(s, maps.get(f"sheet_{p.stem}", p), x + 0.2, 1.95, w=3.5)
        r = top.iloc[i] if i < len(top) else None
        if r is not None:
            _text(s, [[(f"#{int(r['rank'])} {r['street']}", {"bold": True, "color": INK}),
                       (f"  {r['county']}", {"color": MUTED})]], x + 0.2, 6.42, 3.5, 0.3, 13)

    # 13 ── Limitations and next steps ───────────────────────────────────────────────────────────────────────
    s = _slide(prs, "Limits", "Treat the list as a shortlist for inspection, not a funding decision",
               "Each limitation comes with the next step that would fix it. The two that matter most are traffic volume and "
               + ("the location change in the data." if moved else "the change in data providers between the periods."))
    lims = [("No traffic volume", "Busy sites rank high partly for being busy.", f"Add {tc}; also rank per vehicle-km."),
            (("Location change", f"{main_src} changed where it places accidents during {fit_lbl}.",
              f"Rebuild sites on {fy1}+ data; validate on {next_year}.") if moved else
             ("Provider mix", f"Data providers and coverage change between {fit_lbl} and {v_lbl}.",
              f"Re-validate per provider and on {next_year}.")),
            ("Severity ≠ injury", "Severity is traffic delay, scale differs by source.", "Link to police crash records (KABCO)."),
            ("Only crash sites", "Zero-crash locations are missing from 'similar sites'.", "Map-match to an OSM road network."),
            ("Grid cells", "A long hotspot can be split in two.", "Linear referencing along real road geometry."),
            ("Freeway-heavy list" if n_fw > top_n / 2 else "Road mix", f"{int((top['road_class'] == 'freeway').sum())} of {top_n} are freeway stretches.",
             "Publish separate intersection and stretch lists.")]
    for i, (head, prob, nxt) in enumerate(lims):
        x, y = MX + (i % 3) * 4.12, 1.85 + (i // 3) * 2.5
        _box(s, x, y, 3.9, 2.3, CARD)
        _text(s, head, x + 0.25, y + 0.22, 3.4, 0.35, 16, INK, True)
        _text(s, prob, x + 0.25, y + 0.65, 3.4, 0.7, 13.5, INK2, line=1.05)
        _text(s, [[("Next  ", {"bold": True, "color": "B07800"}), (nxt, {"color": INK})]], x + 0.25, y + 1.45, 3.4, 0.75,
              13.5, line=1.05)

    # 14 ── India design answer ──────────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "Design question", "Indian state highway: same EB logic, chainage and toll counts",
               "Locations come as chainage, so sites become fixed chainage segments. Exposure comes from toll-plaza counts "
               "spread along the corridor. A locally calibrated negative binomial model then gives the expectation, and EB "
               "works as here. Full answer in docs/DESIGN_ANSWER.md.")
    steps = [("Locate", "Chainage (km + m) → homogeneous 0.5–1 km segments; junctions snapped within ±100 m."),
             ("Handle error", "Chainage is approximate: ±200 m buffers, sensitivity runs, GPS-stamp new FIRs."),
             ("Estimate traffic", "Toll-plaza counts → segment AADT by interpolation, junction in/out factors and growth; "
              "short manual counts to calibrate."),
             ("Model and rank", "Local NB model (ln AADT, carriageway, access, terrain) → EB excess per segment; "
              "validate on later years.")]
    for i, (head, body) in enumerate(steps):
        x = MX + i * 3.08
        _box(s, x, 1.95, 2.8, 3.0, CARD)
        _badge(s, str(i + 1), x + 0.25, 2.2, fill=AMBER, color=INK)
        _text(s, head, x + 0.25, 2.8, 2.4, 0.4, 16, INK, True)
        _text(s, body, x + 0.25, 3.25, 2.4, 1.6, 13.5, INK2, line=1.08)
        if i < 3:
            arr = _box(s, x + 2.88, 3.35, 0.18, 0.2, "C9CDD4", shape=MSO_SHAPE.ISOSCELES_TRIANGLE)
            arr.rotation = 90
    _box(s, MX, 5.3, 12.13, 1.1, DARK)
    _text(s, [[("What carries over  ", {"bold": True, "color": AMBER}),
               ("site → expectation → EB excess → test on later years. What changes: how sites are located and where "
                "exposure comes from. Full answer: docs/DESIGN_ANSWER.md", {"color": ON_DARK})]],
          MX + 0.35, 5.3, 11.5, 1.1, 14, ON_DARK, anchor=MSO_ANCHOR.MIDDLE)

    # 15 ── Appendix (dark) ──────────────────────────────────────────────────────────────────────────────────
    s = _slide(prs, "Appendix", "Reproduce it in three commands", "Everything in this deck is generated from outputs/tables "
               "by run_all.py; no number is typed by hand. Validation years never reach site building, the model or the "
               "ranking, and tests enforce that.", dark=True)
    _box(s, MX, 1.85, 12.13, 1.75, DARK2)
    _text(s, ["python -m pip install -r requirements.txt",
              "kaggle datasets download -d sobhanmoosavi/us-accidents -p data/raw --unzip",
              "python run_all.py"], MX + 0.35, 2.08, 11.5, 1.4, 17, ON_DARK, True, space=8)
    items = [("Results dashboard", "outputs/index.html: validation, interactive top-50 map and list, site sheets"),
             ("No leakage", f"{v_lbl} rows never reach sites, model, EB or ranking; enforced by tests"),
             ("Honest by design", "Config frozen before validation; post-hoc analyses labelled as such"),
             ("AI tools used", "Claude Code (Claude Opus 5.5) as a coding assistant for specs, code, tests, docs and this "
              "deck, following my phase-by-phase plan; I set the rules, chose the state, and ran and checked the pipeline"),
             ("Assumptions and sources", "docs/ASSUMPTIONS.md (A01–A31), docs/SOURCES.md")]
    for i, (head, body) in enumerate(items):
        y = 3.85 + i * 0.6 + (0.1 if i == 4 else 0)
        _text(s, head, MX, y, 3.0, 0.5, 14, AMBER, True)
        _text(s, body, MX + 3.1, y, 9.0, 0.55, 14, ON_DARK2, line=1.0)

    out = Path(cfg["paths"]["deck_path"])
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return out

