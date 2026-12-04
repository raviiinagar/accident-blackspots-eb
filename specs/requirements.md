# Requirements — Case 3: Which accident blackspots should we fix first?

| | |
|---|---|
| Status | **v3** — v2 reviewed (Prompt 1b); v3 adds post-hoc diagnostics R4.8. See [Revision history](#revision-history). |
| Governing rules | [specs/constitution.md](constitution.md) |
| Source brief | "AI/ML Case Study Assignment", Case 3 (summary in [Appendix A](#appendix-a--brief-case-3)) |
| State | Virginia (`VA`), see A01 |

## How to read this file

- Each requirement has an ID `R<group>.<n>`, a user story, and acceptance criteria (AC) in EARS
  style. Each AC names the test or the output file that proves it.
- **THE SYSTEM** means the pipeline in `src/` run via `run_all.py` with `config.yaml`.
- Fit period `F` = `config.years.fit` = 2016–2019. Validation period `V` = `config.years.validate`
  = 2020–2021. No literal years appear in code (Constitution Art. 4.4).
- Assumptions `A<nn>` are in [docs/ASSUMPTIONS.md](../docs/ASSUMPTIONS.md).

## Glossary

| Term | Meaning here |
|---|---|
| Accident | One row of the US Accidents dataset after cleaning (R0). |
| Site | A fixed location: an **intersection** (cluster of junction-type accidents on non-freeway roads) or a **segment** (one road inside one 500 m grid cell). |
| Road key | Normalised street name, direction suffix removed (e.g. `I-95 N` → `I-95`). |
| Site-year | One site × one calendar year; the unit of the count model. |
| SPF / μ | Safety performance function: expected accidents per site-year given site features. |
| α (alpha) | Negative binomial over-dispersion parameter, Var = μ + αμ². |
| EB | Empirical Bayes estimate (HSM Part C), a weighted mix of μ and the observed count. |
| Excess | EB estimate minus predicted count. |
| Severe | `Severity == 4` (A22). `Severity` measures **impact on traffic**, not injury (A03). |

---

## R0 — Data ingestion and quality

### R0.1 Chunked read and state filter
*As a road authority engineer, I want only my state's accidents loaded from the ~3 GB file, so that
the analysis runs on a laptop and uses only permitted data.*

- **AC1** WHEN ingestion runs, THE SYSTEM SHALL read `config.paths.raw_csv` in chunks of
  `config.ingest.chunksize` rows, loading only `config.ingest.columns`.
- **AC2** WHEN a chunk is read, THE SYSTEM SHALL keep only rows with `State == config.state`
  (unit test on a synthetic CSV with two states).
- **AC3** IF the raw CSV is missing, THEN THE SYSTEM SHALL raise `FileNotFoundError` whose message
  contains the Kaggle download command (unit test).
- **AC4** THE README SHALL record the measured run time of ingestion on the full file.

### R0.2 Timestamp parsing
- **AC1** WHEN `Start_Time` is parsed, THE SYSTEM SHALL accept the mixed formats in the dataset and
  add integer columns `year`, `month`, `hour`, `weekday`.
- **AC2** IF a `Start_Time` cannot be parsed, THEN THE SYSTEM SHALL drop the row and count it in the
  data-quality report.
- **AC3** A unit test SHALL show `"2016-02-08 05:46:00"` and `"2019-06-12 10:10:56.000000000"` parse
  to years 2016 and 2019.

### R0.3 Coordinate and duplicate cleaning
- **AC1** WHEN cleaning runs, THE SYSTEM SHALL drop rows with missing `Start_Lat`/`Start_Lng` or
  outside `config.state_bbox`, and count each reason.
- **AC2** WHEN cleaning runs, THE SYSTEM SHALL drop exact duplicates on
  `config.ingest.duplicate_keys` (`Start_Time`, `Start_Lat`, `Start_Lng`, `Street`), keeping the
  first, and report the number dropped per year and `Source` (A09; unit test).

### R0.4 Persist state data
- **AC1** WHEN ingestion finishes, THE SYSTEM SHALL write `data/interim/accidents_<state>.parquet`;
  `ID` SHALL be unique (test).

### R0.5 Data-quality report
- **AC1** THE SYSTEM SHALL write `outputs/tables/data_quality.csv` with row counts per `year`,
  `Source`, `Severity`, and the `year × Source` and `Source × Severity` cross-tables.
- **AC2** THE report SHALL include rows dropped at each cleaning step.
- **AC3** THE SYSTEM SHALL write `outputs/figures/accidents_per_year_by_source.png` (stacked bars,
  all years in the file) as evidence for coverage drift (R4.5).

---

## R1 — Sites

### R1.1 Metric projection
- **AC1** THE SYSTEM SHALL compute all distances in `config.crs.metric` (metres).
- **AC2** A unit test SHALL confirm two VA points 100 m apart (geodesic) are 100 m ± 1 m apart after projection.

### R1.2 Intersection sites
*As an engineer, I want accidents at one junction grouped together, so that I treat a junction as one
place to redesign.*

- **AC1** THE SYSTEM SHALL cluster fit-period accidents that carry any junction-type flag
  (`config.sites.intersection.flags`) and are **not** on a limited-access road (R1.4), using DBSCAN
  with radius `config.sites.intersection.eps_m` and `min_samples = 1`.
- **AC2** THE SYSTEM SHALL write `outputs/figures/eps_choice.png` (nearest-neighbour distance
  histogram of unique flagged locations, F only), and `specs/design.md` SHALL justify `eps_m` from it.
- **AC3** THE SYSTEM SHALL report cluster diameters (median, 99th percentile, max) in
  `outputs/tables/sites_summary.csv` to show clusters do not chain along corridors.
- **AC4** A unit test on synthetic points SHALL show points 30 m apart join one cluster and points
  300 m apart stay separate at `eps_m = 50`.

### R1.3 Segment sites
*As an engineer, I want the other accidents grouped into road stretches of similar length, so that
stretches can be compared fairly.*

- **AC1** THE SYSTEM SHALL assign every fit-period accident not assigned to an intersection to a
  segment site keyed by (road key, `config.sites.segment.cell_m` grid cell in the metric CRS) (A20).
- **AC2** A unit test SHALL show the road key maps `"I-95 N"`, `"I-95 S"`, `" I-95"`,
  `"Interstate 95"` to `I-95`, and `"Jefferson Davis Hwy"` / `" Jefferson Davis Hwy"` to one key.
- **AC3** `specs/design.md` SHALL justify the cell size and state its effect on stretch length.

### R1.4 Assignment rules
- **AC1** WHEN an accident is on a limited-access road (road class `freeway`, A13), THE SYSTEM SHALL
  assign it to a segment site whatever its junction flags (interchanges belong to the freeway stretch).
- **AC2** WHEN a non-freeway accident without junction flags lies within
  `config.sites.intersection.snap_radius_m` of an intersection centroid, THE SYSTEM SHALL assign it
  to that intersection.
- **AC3** Every fit-period accident with a non-empty street SHALL be assigned to exactly one site;
  accidents with no street are marked unassigned and counted (test).

### R1.5 Site attributes
- **AC1** THE SYSTEM SHALL write `data/processed/sites.parquet` with: `site_id` (unique),
  `site_type` (intersection / segment), `road_class` (freeway / arterial / local, A12), `road_key`,
  majority flags `signal`, `stop`, `crossing`, `county`, `county_group` (R5.1), `lat`, `lon`,
  `n_fit` (fit-period accidents).
- **AC2** THE SYSTEM SHALL write `data/processed/accident_site_map.parquet` (`ID` → `site_id`) for F accidents.
- **AC3** All site attributes SHALL be computed from F accidents only (Constitution Art. 4.3; leakage test R9.1).

### R1.6 Site map and summary
- **AC1** THE SYSTEM SHALL write `outputs/maps/sites.html` (folium) with sites coloured by type, and
  a static `outputs/figures/sites_map.png`.
- **AC2** `outputs/tables/sites_summary.csv` SHALL give: sites by type and road class, distribution of
  F accidents per site, share of sites with exactly one F accident (A07), % of F accidents assigned.

---

## R2 — Expected accidents (count model)

### R2.1 Site-year panel
- **AC1** THE SYSTEM SHALL build a panel with one row per (`site_id`, `year`) for every site and
  every year in F, **including zero-count years**, with columns `n_all` and `n_severe`.
- **AC2** A test SHALL assert `rows = n_sites × n_fit_years` and `Σ n_all` = assigned F accidents.

### R2.2 Model features and structure
- **AC1** THE SYSTEM SHALL fit **separate models for intersections and segments** (A10).
- **AC2** Predictors SHALL be site attributes from R1.5 (road class, flags, county group) plus a year
  effect (absorbs statewide coverage change, A02). No predictor SHALL be derived from the site's own
  accident count.
- **AC3** All segments have the same nominal length (grid cell), so length is constant within the
  segment model and absorbed by the intercept (A20, R5.1).

### R2.3 Poisson baseline
- **AC1** THE SYSTEM SHALL fit a Poisson GLM per site type and save coefficients, log-likelihood,
  AIC, BIC to `outputs/tables/model_coefficients.csv` and `outputs/tables/model_fit.csv`.

### R2.4 Over-dispersion tests
- **AC1** THE SYSTEM SHALL report per site type: Pearson χ²/df of the Poisson fit, the Cameron–Trivedi
  auxiliary-regression test (α estimate, t, p), and the LR test for α = 0 with boundary-corrected p
  (`0.5 · P(χ²₁ > LR)`), in `outputs/tables/model_fit.csv`.
- **AC2** THE SYSTEM SHALL write `outputs/figures/mean_variance.png`: observed variance vs mean of
  counts by bin of predicted μ, with Var = μ and Var = μ + αμ² curves.

### R2.5 Negative binomial and decision
- **AC1** THE SYSTEM SHALL fit an NB2 model per site type and save coefficients, α with 95% CI, AIC, BIC.
- **AC2** THE SYSTEM SHALL select NB2 IF the LR test p < `config.model.test_level` AND Pearson χ²/df > 1,
  ELSE Poisson; the choice SHALL be recorded in `model_fit.csv`.
- **AC3** THE SYSTEM SHALL write `outputs/tables/model_choice.md`: a plain-English paragraph per site
  type citing the R2.4 numbers.

### R2.6 Predictions
- **AC1** THE SYSTEM SHALL write predicted μ per site-year and Σμ per site to `data/processed/predictions.parquet`.
- **AC2** For each Poisson/NB model with intercept, Σ predicted SHALL equal Σ observed within 1% (test).

---

## R3 — Empirical Bayes ranking

### R3.1 EB estimate (HSM form)
- **AC1** THE SYSTEM SHALL compute per site `w = 1 / (1 + α · Σμ)`,
  `N_EB = w · Σμ + (1 − w) · N_obs`, `excess = N_EB − Σμ`, with sums over F.
- **AC2** A unit test SHALL reproduce Σμ = 4, α = 0.5, N_obs = 10 → w = 1/3, N_EB = 8.0, excess = 4.0.
- **AC3** IF Poisson is selected (α = 0), THEN w = 1 and N_EB = Σμ (unit test).

### R3.2 Severity weighting
- **AC1** THE SYSTEM SHALL run EB separately for all accidents and for severe accidents (own models)
  and compute `weighted_excess = excess_all + (W − 1) · excess_severe`, W = `config.severity.severe_weight` (A22).
- **AC2** Every output showing severity SHALL state that `Severity` is a traffic-impact measure whose
  distribution differs by `Source` (A03).
- **AC3** THE SYSTEM SHALL report top-50 overlap for W ∈ `config.severity.sensitivity_weights`.

### R3.3 Ranking output
- **AC1** THE SYSTEM SHALL write `outputs/tables/eb_ranking.csv` with: `site_id`, `site_type`,
  `road_class`, `street`, `county`, `lat`, `lon`, `N_obs`, `N_obs_severe`, `predicted`, `w`, `N_EB`,
  `excess`, `excess_severe`, `weighted_excess`, `rank`, `rank_raw`.
- **AC2** `rank` SHALL be 1..n by `weighted_excess` descending, ties broken by `site_id` (A16; test).

### R3.4 Rank-flip explanation
- **AC1** THE SYSTEM SHALL write `outputs/tables/rank_flips.csv` (5 sites with the largest raw-vs-EB
  rank difference among either top-100) and a sentence per site in `outputs/tables/rank_flips.md`.

---

## R4 — Validation ("Prove it")

### R4.1 Frozen ranking
- **AC1** Validation SHALL use the F site geometry, models and rankings with no refitting or re-clustering.
- **AC2** THE SYSTEM SHALL assign V accidents to F sites with the same rules (intersection within
  `snap_radius_m` of a centroid for non-freeway accidents; else same road key + grid cell), and
  report the share unassigned (A05).

### R4.2 Compare rankings on V
*As an engineer, I want to know which list of 50 really had more accidents later, so that I trust the
method I fund.*

- **AC1** THE SYSTEM SHALL compare top-`config.validation.top_n` lists built from F:
  (a) **EB weighted excess** (the recommended list), (b) **raw total F count**,
  (c) **raw 2019 count** ("last year"), and (d) **EB expected count N_EB** (A04, A11).
- **AC2** For each list THE SYSTEM SHALL report: V accidents (total, severe, severity-weighted),
  and V **excess** (observed V minus the model's expected V scaled to the statewide V level).
- **AC3** THE SYSTEM SHALL report the oracle top-50 (most V accidents) and each list as a % of it.

### R4.3 Ranking-consistency tests (Cheng & Washington 2008)
- **AC1** THE SYSTEM SHALL compute per method: site consistency test (V accidents at the F top-50),
  method consistency test (overlap of the method's F and V top-50), total rank differences test.

### R4.4 Uncertainty
- **AC1** THE SYSTEM SHALL compute a site-bootstrap 95% CI (`bootstrap_resamples`, seed
  `random_seed`) for the difference in V accidents between list (a) and each other list.
- **AC2** Running validation twice SHALL give identical numbers (test).

### R4.5 Coverage drift and data sources
- **AC1** THE SYSTEM SHALL report statewide accidents per year and per `Source`.
- **AC2** THE SYSTEM SHALL repeat R4.2 with V accidents restricted to each major `Source` separately
  (`Source1`, `Source2`), because the dominant source flips between F and V (A14).
- **AC3** The written results SHALL explain how source/coverage changes could favour or penalise each list.

### R4.6 COVID-19
- **AC1** THE SYSTEM SHALL report R4.2 for 2020 alone and 2021 alone.

### R4.7 Honest verdict
- **AC1** THE SYSTEM SHALL write `outputs/tables/validation.csv`, `outputs/tables/validation_summary.md`
  and `outputs/figures/ranking_comparison.png`.
- **AC2** The verdict SHALL say which list had more V accidents and whether the CI excludes 0, and,
  IF EB does not win, THEN why (Constitution Art. 6.1).

### R4.8 Post-hoc diagnostics (added in v3, after the first validation run)
*As an engineer, I want to know why a simple list beat the method, so that I don't draw the wrong conclusion.*

- **AC1** THE SYSTEM SHALL write `outputs/tables/top50_yearly_trend.csv` (accidents per year 2016–2021
  at each list's top-50 sites, plus statewide) and `outputs/tables/location_drift.csv` (per Source × year:
  share of records on the 50 most-used points, share at points used in the first two fit years).
- **AC2** THE SYSTEM SHALL add two same-window lists built from the last fit year only — EB weighted
  excess and EB expected on 2019 — and compare each with the raw 2019 list with a bootstrap CI.
- **AC3** Every output SHALL label these lists and diagnostics "post-hoc"; the frozen primary ranking
  (R3.3) SHALL NOT change (R9.1 AC3).

---

## R5 — Exposure (no traffic volume)

### R5.1 Exposure proxies
- **AC1** The models SHALL use as exposure proxies: site type (separate models), road class, equal
  segment length (by design), and a **county group** effect for regional traffic and reporting
  coverage (A21). Counties with fewer than `config.model.min_sites_per_county` sites are pooled.
- **AC2** No proxy SHALL be derived from the site's own accident counts.
- **AC3** `specs/design.md` SHALL state the bias each proxy leaves.

### R5.2 Limitation statement
- **AC1** THE README, the deck and every site sheet SHALL state that no traffic volume was used.

### R5.3 Optional extension
- **AC1** Real traffic volume (VDOT AADT) is an optional extension; the pipeline SHALL run without it. Default: not used.

---

## R6 — Deliverables

### R6.1 Top-50 map
- **AC1** THE SYSTEM SHALL write `outputs/maps/top50.html` (folium) with popups: rank, type, street,
  N_obs, predicted, N_EB, weighted excess.
- **AC2** THE SYSTEM SHALL write `outputs/figures/top50_map.png`.

### R6.2 Ranking comparison
- **AC1** The V comparison SHALL exist as `outputs/tables/validation.csv` and
  `outputs/figures/ranking_comparison.png` with 95% CIs.

### R6.3 Site sheets for the top 3
- **AC1** THE SYSTEM SHALL write one single-page PDF per top-3 site to `outputs/site_sheets/`.
- **AC2** Each sheet SHALL contain: location mini-map, street and county, site type and features,
  yearly counts 2016–2021 (V years marked "after ranking"), severity mix, time-of-day / weather /
  light pattern, predicted vs observed vs EB, countermeasure themes labelled "hypotheses for field
  inspection, not conclusions", and the no-traffic-volume caveat.

### R6.4 Results dashboard
- **AC1** THE SYSTEM SHALL write `outputs/index.html`, one static page that shows the headline
  validation result with CIs, the top-50 map, the top-50 table, the top-3 site sheets, the method
  in brief and the limitations, with every number read from `outputs/tables`.
- **AC2** The page SHALL need no server or extra Python package: it opens from disk (only the map
  library and map tiles load from the internet), and every local link on it SHALL point to an
  existing output file.

---

## R7 — Design answer (written)

### R7.1 Indian state highway
- **AC1** `docs/DESIGN_ANSWER.md` SHALL cover: chainage linear referencing; segmentation by chainage;
  chainage recording error; segment traffic from toll-plaza counts (growth factors, junction
  in/outflows); local SPF calibration; EB once exposure exists; data-collection improvements.
- **AC2** THE answer SHALL be ≤ 1,000 words and summarised on one slide.

---

## R8 — Packaging

- **R8.1 AC1** `requirements.txt` SHALL pin exact versions.
- **R8.2 AC1** `README.md` SHALL run the full pipeline from a fresh clone in **≤ 4 commands**
  including the Kaggle download (A19). **AC2** It SHALL contain: problem, state, data source,
  commands, outputs, results summary, limitations, an "AI tools used" section.
- **R8.3 AC1** `python run_all.py` SHALL run R0–R6 and the deck from `config.yaml`.
  **AC2** A smoke test SHALL run the whole pipeline on a synthetic ~10k-row CSV in < 2 minutes.
- **R8.4 AC1** `deck/blackspots.pptx` SHALL have 12–15 slides built from `outputs/`.
  **AC2** Numbers on slides SHALL be read from output tables, not typed (test checks the deck text
  contains the headline numbers from `validation.csv`).
- **R8.5 AC1** The README SHALL state which AI tools were used and where; `docs/SOURCES.md` and
  `docs/ASSUMPTIONS.md` SHALL be complete.

---

## R9 — Cross-cutting

### R9.1 Leakage guard
- **AC1** A test SHALL assert that site building, model fitting, EB and ranking functions raise an
  error if given any accident with `year` outside F.
- **AC2** A test SHALL assert that `config.years.validate` is referenced only in `src/validate.py`
  and `run_all.py` (static check over `src/`).
- **AC3** All config values SHALL be frozen before validation is first run; any later change is logged
  in `docs/ASSUMPTIONS.md` with the reason and reported (prevents tuning on V).

### R9.2 Configuration and seeds
- **AC1** All parameters from `config.yaml`; all randomness from `config.project.random_seed`.

### R9.3 Traceability
- **AC1** Every public function in `src/` SHALL have a docstring citing a requirement ID (test).

---

## Out of scope

- Causal effects of countermeasures, CMFs, before/after studies, costs, benefit–cost ranking.
- Injury/fatality severity (not in data, A03). States other than VA. Years after 2021 (A25).
- Map-matching to an external road network (OSM) — listed as next step.
- Traffic volume in the core pipeline (R5.3 optional only). GPU, deep learning, LLMs.

## Open questions → assumptions

All in [docs/ASSUMPTIONS.md](../docs/ASSUMPTIONS.md): A01–A19 from v1; A20–A26 added in review; A27–A30 added during implementation.

---

## Revision history

### v3 (implementation, 2026-12-03)

| # | Change | Reason |
|---|---|---|
| 1 | Added R4.8 post-hoc diagnostics (trend, location drift, same-window EB lists). | First validation run: the raw 2019-only list beat every 2016–19 list, against the brief's expectation. R4.7 AC2 requires explaining why. The primary ranking and config were not changed. |
| 2 | R8.1: `geopandas`/`shapely` are allowed but not used (pyproj does the projection); `kaggle` CLI pinned for the download step only. | Requirements list what the code imports. |
| 3 | R9.1 AC2/static check: integer literals 2020/2021 are banned in `src/`; text labels may name years. | Labels like "Raw count 2019" are presentation, not logic. |
| 4 | R8.2 AC2, R8.5 AC1 (2026-12-04): per-file AI log replaced by an "AI tools used" README section. | The brief asks only which AI tools were used and where (constitution Art. 7 amended). |
| 5 | Added R6.4 results dashboard `outputs/index.html` (2026-12-05). | Gives the panel one page to open after the run; reads the same tables as the deck, so it adds no new numbers. |

### v2 (Prompt 1b review, 2026-12-03)

Reviewer lens: problem framing, approach & data handling, honest evaluation, working code,
communication, practical judgement. Data facts below come from an exploratory profile of the VA
rows (scratch, not part of results).

| # | Finding | Type | Change |
|---|---|---|---|
| 1 | Validation list "EB excess" is not the like-for-like predictor of future **counts**; excess deliberately penalises high-μ sites. Comparing it only on future counts can make EB "lose" unfairly. | Honest evaluation | R4.2: added list (d) EB expected `N_EB` and metric "V excess". |
| 2 | Dominant `Source` flips: Source2 ≈ 80% of F, Source1 ≈ 80% of V. "Restrict to dominant source" is undefined. | Leakage / data | R4.5 AC2: per-source repeat (Source1, Source2). |
| 3 | ~24k exact duplicate rows, almost all Source1 in 2020–2022 → would inflate V. | Data handling | R0.3 AC2: dedup keys from config, report by year × Source. |
| 4 | `Severity` distribution depends on Source (Severity 3 = 48% of Source2, 2% of Source1). Weighting Severity 3 would mostly encode the data provider. | Framing | R3.2: severe = Severity 4 only, separate EB, W in config, sensitivity W ∈ {1,3,10}; A22. |
| 5 | Mixing intersections and segments in one SPF is unfair (different exposure). | Approach | R2.2 AC1: separate models per site type. |
| 6 | No road geometry → "split along the street" not implementable from points alone (ring roads, curves). | Feasibility | R1.3: road key × 500 m grid cell; A20. |
| 7 | Urban/rural proxy undefined and unavailable in data. | Testability | R5.1: county-group effect; A21. |
| 8 | Leakage via tuning: choosing eps/weights after seeing V results. | Hidden leakage | R9.1 AC3: freeze config before validation. |
| 9 | "Test inspects which functions load V" not testable as written. | Testability | R9.1 AC1–AC2 rewritten (guard + static check). |
| 10 | R0.1 AC4 "peak memory < 4 GB" not automatically testable. | Testability | Replaced by recorded run time in README. |
| 11 | Smoke test on "10k-row sample" impossible in a fresh clone (no data). | Testability | R8.3 AC2: synthetic CSV fixture. |
| 12 | Junction flags on freeways are interchanges, not intersections. | Approach | R1.4 AC1 made explicit. |
| 13 | eps 100 m chains clusters to 1.6 km in exploration; chaining must be visible. | Honest evaluation | R1.2 AC3: report cluster diameters. |
| 14 | Selection bias (sites exist only where accidents happened) not measured. | Honest evaluation | R1.6 AC2: share of single-accident sites. |
| 15 | Site sheet lacked the no-volume caveat; R7 page limit vague. | Communication | R6.3 AC2, R7.1 AC2 (≤ 1,000 words). |
| 16 | NB/Poisson decision rule needs to be explicit. | Testability | R2.5 AC2. |

### v1 (Prompt 1, 2026-12-03)
Initial draft.

---

## Appendix A — Brief (Case 3)

> Rank the road locations in one state that most need safety work, the way road-safety engineers do,
> and prove the ranking predicts future accidents better than a simple count. A road authority can
> redesign 50 locations; ranking by last year's count suffers from regression to the mean; engineers
> use Empirical Bayes. Data: US Accidents (2016–2023), one state, no traffic volume (say how you
> handle it). Tasks: (1) sites — intersections and stretches, justified rules, map; (2) expected
> accidents from 2016–2019, Poisson vs NB; (3) EB ranking by excess, severe accidents weighted more;
> (4) rank on 2016–19, test on 2020–21 vs top 50 by raw count, discuss source/coverage changes;
> (5) written design for an Indian state highway with chainage and toll-plaza counts. Deliverables:
> code, top-50 map, comparison of the rankings on 2020–21, one-page sheet for the top 3 sites;
> requirements.txt; README in under 5 commands; 12–15 slide PPT.
