# Technical Design — Case 3: Accident blackspots (Virginia)

| | |
|---|---|
| Status | v2 — includes the Prompt 2b road-safety review ([§12](#12-road-safety-review-prompt-2b)) |
| Implements | [specs/requirements.md](requirements.md) v2 |
| Rules | [specs/constitution.md](constitution.md) |

Numbers quoted from "exploration" come from a one-off profile of the VA rows (2016–2019 only for
anything that shapes the method). They justify choices; the pipeline recomputes everything.

---

## 1. Architecture and data flow (R0–R6, R8.3)

```mermaid
flowchart LR
  A[data/raw/US_Accidents_March23.csv] -->|ingest.py: chunks, VA, parse, clean, dedup| B[(data/interim/accidents_VA.parquet)]
  B --> Q[outputs/tables/data_quality.csv + figure]
  B -->|split by config.years| F[F accidents 2016-2019]
  B -->|split by config.years| V[V accidents 2020-2021]
  F -->|sites.py: road key, road class, DBSCAN, grid| S[(sites.parquet + accident_site_map.parquet)]
  S -->|features.py| P[(panel_fit.parquet: site x year, zeros)]
  P -->|model.py: Poisson -> tests -> NB2, per site type| M[(predictions.parquet + model tables)]
  M -->|eb.py: HSM EB, all + severe| R[(eb_ranking.csv)]
  R --> VAL
  V -->|validate.py ONLY: assign to frozen sites| VAL[validate.py: 4 lists, SCT/MCT/TRDT, bootstrap, per-Source, COVID]
  VAL --> O[validation.csv / summary.md / figure]
  R --> REP[report.py: maps, site sheets]
  VAL --> REP
  O --> D[deck.py: blackspots.pptx]
  O --> DB[dashboard.py: outputs/index.html]
  REP --> D
```

`run_all.py` calls the steps in this order. Each step reads its inputs from disk, so any step can be
re-run alone. **Only `validate.py` selects V years** (R9.1).

## 2. Module layout

| Module | Responsibility | Requirements |
|---|---|---|
| `src/config.py` | Load `config.yaml` into a dict; `require_years(df, years)` leakage guard. | R9.1, R9.2 |
| `src/ingest.py` | Chunked read, state filter, time parsing, cleaning, dedup, parquet, data-quality report. | R0.1–R0.5 |
| `src/sites.py` | Projection, road key, road class, intersection DBSCAN, snapping, grid segments, site attributes, F-assignment. | R1.1–R1.5, R5.1 |
| `src/features.py` | Site-year panel with zeros; county groups; model frame. | R2.1, R2.2 |
| `src/model.py` | Poisson, dispersion tests, NB2, decision, predictions, model tables, mean–variance plot. | R2.3–R2.6 |
| `src/eb.py` | EB formulas, severity weighting, ranking, sensitivity, rank flips. | R3.1–R3.4 |
| `src/validate.py` | Assign V accidents to frozen sites; 4 lists; SCT/MCT/TRDT; bootstrap; per-Source; COVID; verdict. | R4.1–R4.7 |
| `src/report.py` | Folium maps, static maps, data-quality and site figures, site sheets (PDF). | R0.5, R1.6, R6.1–R6.3 |
| `src/deck.py` | Build the pptx from `outputs/`. | R8.4 |
| `src/dashboard.py` | Build the single-page results dashboard `outputs/index.html` from `outputs/`. | R6.4 |
| `run_all.py` | Orchestrates all steps. | R8.3 |

All functions are small and pure where possible: they take DataFrames/arrays and return
DataFrames/arrays. File I/O lives in one `run(cfg)` function per module.

## 3. Data schemas

| Table | Primary key | Columns (dtype) |
|---|---|---|
| `data/interim/accidents_VA.parquet` | `ID` | `ID` str, `Source` str, `Severity` int8, `Start_Time` datetime64, `year` int16, `month` int8, `hour` int8, `weekday` int8, `lat` float64, `lon` float64, `Street` str, `City` str, `County` str, flags `Junction, Traffic_Signal, Stop, Crossing, Roundabout, Give_Way, Railway` bool, `Weather_Condition` str, `Sunrise_Sunset` str |
| `data/processed/sites.parquet` | `site_id` | `site_id` str (`INT-00001` / `SEG-00001`), `site_type` {intersection, segment}, `road_key` str, `street` str (most common raw name), `road_class` {freeway, arterial, local}, `signal`, `stop`, `crossing` bool (majority), `county` str, `county_group` str, `x`, `y` float (EPSG:3968), `lat`, `lon` float, `cell_x`, `cell_y` int (segments), `diam_m` float (intersections), `n_fit` int |
| `data/processed/accident_site_map.parquet` | `ID` | `ID`, `site_id`, `year` |
| `data/processed/panel_fit.parquet` | (`site_id`, `year`) | + `n_all` int, `n_severe` int, site attributes |
| `data/processed/predictions.parquet` | (`site_id`, `year`) | `mu_all`, `mu_severe` float |
| `outputs/tables/eb_ranking.csv` | `site_id` | as R3.3 AC1 |
| `data/processed/v_counts.parquet` | (`site_id`, `year`) | V counts per site-year: `n_all`, `n_severe`, `n_source1`, `n_source2` (written by validate.py) |

## 4. Site definition (R1, R5)

### 4.1 Projection
EPSG:3968 (NAD83 / Virginia Lambert, metres) covers the whole state with low distortion, so one
CRS serves every distance. EPSG:5070 (CONUS Albers) is an equivalent alternative.

### 4.2 Road key and road class (A12)
- **Road key**: strip, upper-case, collapse spaces; `INTERSTATE 95`, `I 95` → `I-95`; drop a
  trailing direction token (`N S E W NB SB EB WB`); expand nothing else. Both carriageways of a
  divided road become one key (one redesign covers both).
- **Road class** by regex on the road key, first match wins (patterns in `config.roads`):
  `freeway`: `^I-\d`, `BELTWAY|BLTWY|EXPY|EXPRESSWAY|FREEWAY|FWY|TURNPIKE|TPKE|HENRY SHIRLEY|DULLES (ACCESS|TOLL)|VA BEACH NORFOLK|HAMPTON ROADS`;
  `arterial`: `^(US|VA|SR)[- ]?\d|ROUTE|RTE|HWY|HIGHWAY|PIKE|PKWY|PARKWAY|BLVD|BOULEVARD|BYP|BYPASS`;
  else `local`. Exploration: freeway ≈ 43% of F accidents.

### 4.3 Intersection sites (R1.2, A24)
1. Candidates: F accidents with any of `Junction, Traffic_Signal, Stop, Crossing, Roundabout,
   Give_Way` **and** road class ≠ freeway (A13). Exploration: 17.7k accidents at 7.2k unique points.
2. DBSCAN, metric coordinates, `eps = 50 m`, `min_samples = 1` (every candidate belongs to a site;
   single-accident junctions are valid sites). Input sorted by (`x`, `y`, `ID`) for determinism.
3. **Why 50 m**: the nearest-neighbour distance between unique flagged points (F only) falls off
   steeply — 3.1k points have a neighbour within 10 m (the same junction geocoded slightly
   differently) — and flattens into a long tail at ~50 m; density per metre is lowest at 50–75 m
   and rises slightly again around 100 m (the next junction). 50 m is the elbow; it is also ~ the HSM intersection influence distance (250 ft ≈ 76 m) minus
   typical geocoding error. At 50 m, the 99th-percentile cluster diameter is 69 m (max 149 m); at
   100 m clusters chain along corridors to 1.6 km. `eps_choice.png` reproduces this.
4. Centroid = mean `x, y` of members.
5. **Snapping (R1.4 AC2)**: non-freeway F accidents *without* flags within 50 m of a centroid join
   that intersection (flags come from nearby map features and miss some junctions; 7% of unflagged
   non-freeway accidents are within 50 m).

### 4.4 Segment sites (R1.3, A20)
All remaining F accidents with a non-empty road key → site key (`road_key`, `floor(x/500)`,
`floor(y/500)`).

**Why a grid and why 500 m**: the data has points, not road lines, so "distance along the street"
cannot be measured reliably on curved or ring roads. A 500 m cell gives stretches of 0–707 m (mean
chord ≈ 390 m for a straight road), close to the 0.1–0.5 mile (160–800 m) segments common in
network screening; small enough to point at one redesign, large enough that most sites have more
than one accident. All segments are treated as one nominal length (bias in §12).

### 4.5 Site attributes (R1.5)
- `road_class`: segments — class of the road key; intersections — highest class among members (arterial > local).
- `signal`, `stop`, `crossing`: majority (> 50%) of member accidents' flags (majority, not "any",
  so that more accidents do not mechanically switch a flag on).
- `county`: mode of members' `County`; `street`: mode of raw `Street`.
- `county_group` (R5.1): computed per site type; counties with < 30 sites of that type → `OTHER`.
- `n_fit`: F accident count (used only for EB, never as a predictor).

## 5. Exposure handling (R5, A06, A21)

| Proxy | How | Bias it leaves |
|---|---|---|
| Site type | Separate SPF for intersections and segments. | None between types; ranking pools excess (accidents / 4 yrs). |
| Road class | Categorical predictor. | Volume differs widely within a class (e.g. I-95 vs I-77). |
| Segment length | Equal nominal 500 m cells. | Corner clips have shorter real length → fewer accidents → look safer. |
| County group | Categorical predictor. | Captures metro vs rural and provider coverage; not within-county differences. |
| Year | Categorical predictor. | Absorbs statewide coverage growth, not spatially uneven growth. |

**Consequence**: high-volume freeway cells can still rank high partly because of volume. This is
stated wherever rankings appear (R5.2). **Extension**: VDOT publishes AADT by route segment; with
it, add `ln(AADT)` as a covariate. Not a dependency.

## 6. Count model (R2)

- Panel: every site × every F year, zeros included (R2.1). Exploration: ~4.3k intersections and
  ~15.3k segments → ~78k site-years.
- Formula per site type (patsy):
  `n ~ C(road_class) + signal + stop + crossing + C(county_group) + C(year)`.
- **Poisson GLM** (statsmodels `GLM`, `Poisson`) → Pearson χ²/df.
- **Cameron–Trivedi**: OLS without intercept of `((y − μ)² − y) / μ` on `μ`; slope = α̂, t-test.
- **NB2** (statsmodels `NegativeBinomial`, `loglike_method="nb2"`, ML for α), start values from
  Poisson. **LR test**: `LR = 2(ℓ_NB − ℓ_P)`, `p = 0.5 · χ²₁.sf(LR)` (α = 0 is on the boundary).
  Coefficient table uses **cluster-robust SEs by site** (the same site appears in 4 years).
- **Decision rule** (R2.5 AC2): NB2 if `p < 0.05` and Pearson χ²/df > 1, else Poisson.
- **Severe models**: same formula on `n_severe` (Severity 4). If an NB2 fit fails to converge,
  refit without `C(county_group)` and record that.
- Predictions: `mu_all`, `mu_severe` per site-year.

## 7. Empirical Bayes (R3, A22)

HSM Part C, per site, sums over F years, α of the site's own model (type × all/severe):

```
w      = 1 / (1 + α · Σμ)
N_EB   = w · Σμ + (1 − w) · N_obs
excess = N_EB − Σμ
```

Worked check (unit test): Σμ = 4, α = 0.5, N = 10 → w = 1/3, N_EB = 4/3 + 20/3 = 8.0, excess = 4.0.

**Severity weighting — chosen: separate EB for severe accidents.**
`weighted_excess = excess_all + (W − 1) · excess_severe`, W = 3. This equals weighting non-severe
excess by 1 and severe excess by W, and it keeps every EB on true counts (EB on weighted EPDO
counts has no NB likelihood). Alternative rejected: EPDO weights 1/1/3/10 per Severity level,
because Severity 3 mostly encodes the data provider (A03).

Ranking: `rank` by `weighted_excess` desc, ties by `site_id`. Sensitivity: top-50 overlap for
W = 1, 3, 10. Rank flips: among sites in either the EB or raw top-100, the 5 largest |rank_EB −
rank_raw|, each with a generated sentence ("high raw count but high μ for a <class> <type>, so
excess is modest" / "few accidents but far above μ for its type").

## 8. Validation (R4)

**Assignment of V accidents (A26)**: the same cleaning and road key/class; non-freeway accidents
with flags *or* within 50 m of an F intersection centroid → nearest intersection within 50 m;
otherwise → segment site with the same (road key, cell) if it exists; else unassigned.

**Lists (top 50, from F only)**: (a) EB weighted excess, (b) raw F total, (c) raw 2019 count,
(d) EB expected `N_EB` (all accidents). Ties by `site_id`.

**Metrics per list**:
- V accidents: total, severe, severity-weighted (`n + (W−1)·n_severe`), per site per year.
- V excess: `Σ(N_V − μ_V)`, where `μ_V = Σμ_F · g` and `g = N_V / N_F` within each
  (site type × road class) group over all sites — this rescales the F model to V coverage.
- % of oracle (top 50 by V total).
- Cheng & Washington (2008): **SCT** = V accidents at the method's F top-50 (higher better);
  **MCT** = |top-50 in F ∩ top-50 in V| when the method is re-applied to V data (raw total → V
  total, raw last year → 2021 count, EB → EB with `μ_V`, same α); **TRDT** = Σ over the F top-50 of
  |rank_F − rank_V| (lower better).
- **Bootstrap** (1000, seed 42): resample all sites with replacement; in each replicate each list is
  the top 50 of the resampled sites by its F score; record each list's V total and the difference
  (a) − (b), (a) − (c), (a) − (d). 95% percentile CI.
- **Coverage**: statewide counts per year × Source; the whole comparison repeated counting only
  Source1 V accidents and only Source2 V accidents; and for 2020 alone and 2021 alone (COVID).
- **Verdict** (generated text, `validation_summary.md`): which list had more V accidents, CI
  excludes 0 or not, and the reasons if (a) does not win.

### 8.1 Post-hoc diagnostics (R4.8, added in v3)

Added after the first validation run showed the raw 2019 list beating every 2016–19 list. The frozen
primary ranking is unchanged.
- **Trend**: accidents per year 2016–2021 at each list's top 50 (from the F mapping and V counts).
- **Location drift**: per Source × year, the share of records on the 50 most-used points (rounded to
  5 decimals ≈ 1 m) and the share at points the same Source used in the first two fit years. A sharp
  drop means the provider changed how it geocodes.
- **Same-window lists**: EB on the last fit year only (`Σμ` = μ of 2019, `N` = 2019 count, same α),
  ranked by weighted excess and by `N_EB`. These are compared with the raw 2019 list using the same
  bootstrap. This separates "EB vs raw" from "4 years vs 1 year".

## 9. Outputs (R6)

- `outputs/maps/sites.html`: folium GeoJSON circle markers, colour by type (all sites).
- `outputs/maps/top50.html`: markers sized by weighted excess; popup per R6.1.
- Static maps (`sites_map.png`, `top50_map.png`): all F accidents as a light-grey point cloud
  (which traces the road network without any basemap download) plus coloured sites.
- `ranking_comparison.png`: V totals per list with bootstrap CIs; second panel V excess.
- Site sheet (A4 PDF, matplotlib, one page): header (rank, street, county, type, class, flags); mini
  point-map (500 m around the site, F and V accidents, site members highlighted); yearly counts
  2016–2021 with V shaded "after ranking"; severity mix; hour-of-day; top weather; day/night;
  predicted vs observed vs EB table; countermeasure themes from simple rules (night share > 35% →
  lighting/delineation; adverse-weather share > 25% → friction/drainage; signalised →
  phasing/clearance; freeway → ramp/merge/sign review; peak-hour share > 50% → queue warning)
  under the heading "Hypotheses for field inspection, not conclusions"; no-volume caveat.
- `outputs/index.html` (R6.4, added 2026-12-05): one static, interactive page, built last by
  `src/dashboard.py` from the same tables as the deck (data embedded as JSON; charts drawn as SVG by
  plain JavaScript; map with Leaflet from a CDN). Sections: KPI tiles and three takeaways; validation
  bar chart with bootstrap CIs and a scenario filter (all sources, per Source, per year) plus a table
  view; top-50 explorer (map, sortable/filterable table with per-year sparklines, and a site detail
  panel with the EB numbers and yearly counts); the drift diagnostic as two line charts; the three
  site sheets (PNG linked to PDF); method; limitations; file links. Colours come from a
  colour-blind-checked categorical palette; post-hoc lists are hatched or dashed. Links are
  relative, so the `outputs/` folder opens from disk with no server.

## 10. Testing strategy

| Test | What | Req |
|---|---|---|
| `test_ingest.py` | state filter, mixed time parse, dedup, missing-file message | R0.1–R0.4 |
| `test_sites.py` | road key, road class, projection 100 m, DBSCAN 30 m vs 300 m, snapping, one-site-per-accident | R1.1–R1.4 |
| `test_features.py` | panel rows = sites × years, sums match, zeros present | R2.1 |
| `test_model.py` | Poisson Σμ = Σy on synthetic data; NB chosen on over-dispersed synthetic data, Poisson on Poisson data | R2.3–R2.6 |
| `test_eb.py` | hand example, α = 0 case, ranking order and ties | R3.1–R3.3 |
| `test_validate.py` | assignment to frozen sites, MCT/TRDT on toy lists, bootstrap determinism | R4 |
| `test_leakage.py` | guard raises on V years; static check that `validate` years are used only in `validate.py`/`run_all.py` | R9.1 |
| `test_traceability.py` | every public function docstring cites `R\d` | R9.3 |
| `test_smoke.py` | whole pipeline on a synthetic ~10k-row CSV in a temp dir | R8.3 |
| `test_deck.py` | deck has 12–15 slides and contains the headline numbers from `validation.csv` | R8.4 |
| `test_dashboard.py` | dashboard contains the headline numbers from `validation.csv`; every local link resolves | R6.4 |

## 11. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Source flip between F and V biases the test | Per-Source repeat; per group scaling `g`; stated in verdict. |
| Severity not comparable across sources | Severe = Sev 4 only; weight sensitivity; caveat everywhere. |
| No traffic volume | Proxies + caveat; AADT extension documented. |
| Duplicated records inflate V | Dedup with report by year × Source. |
| DBSCAN chaining | eps from data, diameter report. |
| NB fails to converge (severe, many dummies) | Poisson start values; fallback without county. |
| Grid splits a hotspot across cells | Accepted; noted on site sheets; OSM map-matching as next step. |
| Memory on 3 GB CSV | `usecols` + chunks; VA only ~300k rows. |
| Tuning on V | Config frozen before first validation run (R9.1 AC3). |

## 12. Road-safety review (Prompt 2b)

Critique as an HSM-literate road-safety engineer, and what changed.

| # | Critique | Fix in this design |
|---|---|---|
| 1 | **One SPF for intersections and segments** mixes different exposure units (entering vs passing traffic). | Separate SPFs per site type (§6); ranking pools *excess* in accidents per 4 years, which is comparable in units. |
| 2 | **Segment length offset** is impossible without geometry; a fake offset (e.g. span of accident points) would be circular (more accidents → longer span → more expected). | Equal nominal cells, no offset; bias (corner clips look safer) documented; EB shrinks low counts. |
| 3 | **Sites exist only because an accident happened** — the reference group omits zero-crash locations, so μ is biased up and "similar sites" are not a random sample. | Accepted and quantified (share of single-accident sites, R1.6). All four validation lists share the same site population, so the comparison is fair even if absolute excess is biased. |
| 4 | **α from a pooled site-year NB** treats years as independent while HSM EB assumes a persistent site effect. | Marginally each year is NB with the same α under a persistent gamma effect, so α is usable; SEs are cluster-robust by site. |
| 5 | **Excess favours high-volume sites** without AADT; the "top 50" can become a list of freeway cells. | Road class + county effects; caveat; also report the top 10 intersections separately so the authority sees junction candidates. |
| 6 | **Severity ≠ injury**, and its scale varies by provider. | Severe = Sev 4 only, moderate W = 3, sensitivity W = 1/3/10. |
| 7 | **Year effects** absorb statewide drift but not provider changes that differ by road type. | V scaling `g` per type × road class; per-Source repeat. |
| 8 | **Interchanges** are true hotspots but freeway junction flags were being clustered as intersections. | Freeway accidents always go to freeway cells. |
| 9 | **Raw "last year" baseline** must use only 2019, and EB must be compared like-for-like. | List (c) = 2019 count; list (d) N_EB added. |
| 10 | **County effect could hide a county-wide problem**: if a whole county is dangerous, its sites get high μ and low excess. | Accepted: the question is which *locations* to fix; noted as limitation. |

## 13. Decisions log

| Decision | Alternatives considered | Why chosen |
|---|---|---|
| State = VA | GA, PA | Mid-size (303k rows), one time zone, mix of urban/rural. |
| CRS EPSG:3968 | EPSG:5070, UTM 17N/18N | VA spans two UTM zones; Virginia Lambert is metric statewide. |
| DBSCAN eps 50 m, min_samples 1 | 30/75/100 m; HDBSCAN | Elbow in NN histogram; no chaining; every flagged accident placed. |
| Freeway junctions → segments | Cluster as intersections | Grade-separated; HSM treats freeway segments/ramps separately. |
| 500 m grid cells | Linear referencing via PCA; OSM map-matching | No geometry; grid is robust and explainable; OSM adds a large dependency. |
| Separate SPFs per type | One model with type dummy | Different exposure mechanisms (HSM practice). |
| County group effect | Census urban areas; accident-density proxy | No external download; density proxy would be circular. |
| NB2 vs Poisson by LR + Pearson | AIC only | Formal test as the brief asks. |
| Severity via separate severe EB, W = 3 | EPDO 1/1/3/10 per level | Severity 3 is provider-driven; EB needs counts. |
| Rank by weighted excess | N_EB, PSI per km | Brief asks for excess; N_EB kept as validation list (d). |
| 4 validation lists | Only EB vs raw total | Brief mentions both "raw count" and "last year's count"; (d) is the like-for-like predictor. |
| Site bootstrap | Poisson parametric | Captures which sites exist and their outcomes jointly; no model assumption. |
| Python 3.11 venv via uv | system 3.12 | Constitution Art. 8.1. |
