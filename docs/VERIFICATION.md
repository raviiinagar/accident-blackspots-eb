# Verification (Phase 6) — every acceptance criterion vs the repository

Checked by acting as the assessment panel after a **fresh run**: all generated files were deleted
(`data/interim`, `data/processed`, `outputs/*`, `deck/*.pptx`), then `python run_all.py` was run in a
newly created Python 3.11 venv installed only from `requirements.txt`. The Kaggle download step was not
repeated, because the CSV was already in `data/raw`. Evidence = file path and number.

Fresh run: `[ingest] 19.6s, [sites] 29.0s, [model] 312.1s, [eb] 0.9s, [validate] 5.1s, [report] 4.8s,
[deck] 0.6s` — **414 s total, exit code 0**. Every output was regenerated, and re-running produced
byte-identical `eb_ranking.csv` and `validation.csv`. `python -m pytest`: **27 passed**.

**Summary: 46 rows PASS, 1 FAIL (R2.6 AC2, no effect on the result).**

| Req / AC | Status | Evidence |
|---|---|---|
| R0.1 AC1–AC3 | PASS | `src/ingest.py` `read_state_chunks` (usecols, chunks); tests `test_state_filter_and_missing_file` |
| R0.1 AC4 | PASS | README: ingestion 20 s |
| R0.2 AC1–AC3 | PASS | `test_mixed_time_parsing`; `data_quality.csv` unparseable_time = 0 |
| R0.3 AC1–AC2 | PASS | `data_quality.csv`: 303,301 read; 0 missing coordinates; 0 outside bbox; 29,187 exact duplicates (by year × Source in `duplicates_year_x_source`); `test_coords_and_dedup` |
| R0.4 AC1 | PASS | `data/interim/accidents_VA.parquet`, 274,114 rows, ID unique |
| R0.5 AC1–AC3 | PASS | `data_quality.csv` (year, Source, Severity, cross-tables, drops); `figures/accidents_per_year_by_source.png` |
| R1.1 AC1–AC2 | PASS | EPSG:3968; `test_projection_100m` |
| R1.2 AC1–AC4 | PASS | DBSCAN eps 50 m, min_samples 1; `figures/eps_choice.png`; diameters median 0 m, p99 80 m, max 151 m (`sites_summary.csv`); `test_dbscan_30m_joins_300m_separates` |
| R1.3 AC1–AC3 | PASS | road key × 500 m cell; `test_road_key_and_class`; design §4.4 |
| R1.4 AC1–AC3 | PASS | `test_each_accident_one_site` (freeway → SEG); share assigned 1.0; unassigned 0 |
| R1.5 AC1–AC3 | PASS | `sites.parquet` (19,413 rows, all columns); `accident_site_map.parquet` years 2016–2019 only |
| R1.6 AC1–AC2 | PASS | `maps/sites.html`, `figures/sites_map.png`; single-accident share 41% (intersections), 59% (segments) |
| R2.1 AC1–AC2 | PASS | panel 77,652 rows = 19,413 × 4; Σ n_all = 79,684 = assigned F accidents; `test_panel_shape_and_sums` |
| R2.2 AC1–AC3 | PASS | separate models per type (`model_fit.csv`); formula has no count-derived term |
| R2.3 AC1 | PASS | `model_coefficients.csv`, `model_fit.csv` |
| R2.4 AC1–AC2 | PASS | Pearson χ²/df 5.63 / 4.67; Cameron–Trivedi α̂ 4.31 / 3.04 (p ≈ 0); LR 68,683 / 13,501 (p ≈ 0); `figures/mean_variance.png` |
| R2.5 AC1–AC3 | PASS | NB2 α 1.90 (CI 1.81–2.00) segments, 1.48 (1.34–1.62) intersections; chosen nb2 ×4; `model_choice.md`. Segment-severe NB2 refit without county (recorded in `note`) |
| R2.6 AC1 | PASS | `data/processed/predictions.parquet` |
| **R2.6 AC2** | **FAIL** | Σμ/Σy = 0.998 / 1.000 (intersections all/severe), 0.999 (segments severe), but **0.982 for segments-all**, outside 1%. The NB2 maximum-likelihood score equations weight residuals by 1/(1+αμ), so totals are not matched exactly (only Poisson guarantees this). **Impact checked:** rescaling μ by C = Σy/Σμ (HSM calibration factor 1.018) and recomputing EB gives the **same top 50 (50/50 overlap)**. Not changed in the code, to keep the frozen ranking. |
| R3.1 AC1–AC3 | PASS | `test_eb_hand_example` (w = 1/3, N_EB = 8, excess = 4); `test_eb_poisson_alpha_zero` |
| R3.2 AC1–AC3 | PASS | weighted_excess with W = 3; caveat in site sheets, deck slide 3, README, verdict, map popups; `severity_sensitivity.csv`: overlap 50/50 at W = 1, 45/50 at W = 10 |
| R3.3 AC1–AC2 | PASS | `eb_ranking.csv` columns; ranks consecutive, weighted_excess monotone; `test_weighted_excess_and_rank_ties` |
| R3.4 AC1 | PASS | `rank_flips.csv`, `rank_flips.md` |
| R4.1 AC1–AC2 | PASS | `assign_to_frozen_sites`; unassigned 28.2% (`validation_meta.json`); `test_frozen_assignment_matches_fit` |
| R4.2 AC1–AC3 | PASS | `validation.csv`: 4 pre-specified lists + 2 post-hoc + oracle; totals, severe, weighted, per site-year, excess, % of oracle |
| R4.3 AC1 | PASS | `validation_tests.csv` (SCT, MCT, TRDT); `test_consistency_tests_toy` |
| R4.4 AC1–AC2 | PASS | `validation_bootstrap.csv` (1000 reps, seed 42); `test_bootstrap_deterministic`; fresh rerun identical |
| R4.5 AC1–AC3 | PASS | `coverage_by_year_source.csv`; Source1-only and Source2-only scenarios; verdict explains the source flip |
| R4.6 AC1 | PASS | 2020-only and 2021-only scenarios |
| R4.7 AC1–AC2 | PASS | `validation_summary.md`, `figures/ranking_comparison.png`; states that EB did not beat raw counts, and why |
| R4.8 AC1–AC3 | PASS | `top50_yearly_trend.csv`, `location_drift.csv`, `figures/location_drift.png`; post-hoc lists labelled; primary ranking unchanged (byte-identical) |
| R5.1 AC1–AC3 | PASS | design §5 table; county groups ≥30 sites |
| R5.2 AC1 | PASS | README Limitations; deck slides 5 and 13; every site sheet; map popups |
| R5.3 AC1 | PASS | `docs/SOURCES.md` lists AADT as an unused extension |
| R6.1 AC1–AC2 | PASS | `maps/top50.html` (popups), `figures/top50_map.png` |
| R6.2 AC1 | PASS | `validation.csv` + chart with 95% CIs |
| R6.3 AC1–AC2 | PASS | 3 PDFs, 1 page each; all required panels and caveats |
| R6.4 AC1–AC2 | PASS | `outputs/index.html` (step `dashboard` in `run_all.py`); `test_dashboard_numbers_and_links` checks headline numbers and that every local link resolves; interactions (scenario filter, type filter, sort, row → map and detail panel) checked in a headless browser |
| R7.1 AC1–AC2 | PASS | `docs/DESIGN_ANSWER.md` (760 words); deck slide 14 |
| R8.1 AC1 | PASS | `requirements.txt` pinned; installed into a fresh 3.11 venv |
| R8.2 AC1–AC2 | PASS | README: 3 commands; all sections present, including "AI tools used" |
| R8.3 AC1–AC2 | PASS | `run_all.py`; `test_smoke.py` ≈ 16 s on a synthetic CSV |
| R8.4 AC1–AC2 | PASS | 15 slides; `test_deck_matches_tables` |
| R8.5 AC1 | PASS | README "AI tools used" section (also deck slide 15); `docs/SOURCES.md`, `docs/ASSUMPTIONS.md` complete |
| R9.1 AC1–AC3 | PASS | `test_leakage.py` (5 tests); `config.yaml` not edited after the first validation run |
| R9.2 AC1 | PASS | all parameters and the seed in `config.yaml` |
| R9.3 AC1 | PASS | `test_traceability.py` |


## Likely panel questions, with short answers grounded in the results

**1. "Your EB list did not beat the raw count. Why should we use EB?"**
On 2016–19 data, EB and the raw count tie (3,334 vs 3,447; difference CI −190 to +229). On the same
2019-only window, EB beat the raw count (4,972 vs 4,806, +166, CI −30 to +354): the right direction, but
not conclusive. The bigger effect is not luck but a data change. The provider that supplies 79% of the
2016–19 records changed how it places accidents in 2018–19. Its 2016–18 hotspots were partly piles of
snapped records that later faded, which hurts every multi-year list. EB corrects for regression to the
mean; it cannot correct a change in how the data is generated. I would rebuild the sites on 2019+ data
and re-validate on 2022.

**2. "Why negative binomial?"**
The Poisson model's Pearson χ²/df is 5.6 for segments and 4.7 for intersections, where Poisson implies 1.
The Cameron–Trivedi test and the boundary-corrected LR test both reject α = 0 (p ≈ 0), and AIC falls
from 203,966 to 135,285 for segments. Sites differ in risk far more than chance explains (traffic,
geometry, reporting), and α is exactly what sets the EB weight `w = 1/(1+αΣμ)`.

**3. "How did you handle the missing traffic volume?"**
With proxies: separate models per site type, road class parsed from street names, equal 500 m cells
(so segment length is constant), and a county effect for regional traffic and reporting coverage. The
bias is stated on every output: busy freeway cells can still rank high partly because they are busy.
That is why 42 of the top 50 are freeway cells. The fix is VDOT AADT as `ln(AADT)` in the model.

**4. "How do you know there is no leakage?"**
Sites, site attributes, models, EB and ranks are built from 2016–19 only. `require_years` guards raise
an error if any other year reaches them (tested). A static test checks that only `src/validate.py` reads
the validation-year setting. Config was frozen before validation; the analyses added after seeing the
result are labelled post-hoc and did not change the primary ranking.

**5. "Why 50 m and 500 m?"**
50 m: the nearest-neighbour distances between junction-flagged locations fall steeply to an elbow at
~50 m (the same junction geocoded slightly differently) and are flat beyond it (other locations). At
50 m, 99% of clusters are under 80 m across. At 100 m, clusters chain along corridors for 1.6 km. 500 m:
without road geometry a grid is the reproducible option. It gives stretches of 0–700 m, comparable to
network-screening segments. The cost is that a hotspot can be split between two cells.
