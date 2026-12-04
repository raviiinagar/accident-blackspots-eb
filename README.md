# Which accident blackspots should we fix first? — Virginia

Case 3 of the AI/ML case study: rank the road locations in one US state that most need safety work,
using the **Empirical Bayes (EB)** method from the Highway Safety Manual. The ranking is built on
**2016–2019** and then tested on **2020–2021** against a plain "rank by accident count" list.

- **State:** Virginia (`VA`), an assumption (A01). Change `state` in `config.yaml` to rerun for another state ([how](#run-it-for-another-state)).
- **Data:** Kaggle *US Accidents (2016–2023)*, `sobhanmoosavi/us-accidents` (CC BY-NC-SA 4.0). See [docs/SOURCES.md](docs/SOURCES.md).
- **No traffic volume** is in the data. Exposure is approximated by site type, road class, equal-length segments and a county effect ([specs/design.md §5](specs/design.md)).

## Run it (3 commands, Python 3.11)

You need a Kaggle API token in `~/.kaggle/` (free account) and an active Python 3.11 environment,
e.g. `py -3.11 -m venv .venv` then `.venv\Scripts\activate` (Windows) or `python3.11 -m venv .venv && source .venv/bin/activate`.

```bash
python -m pip install -r requirements.txt
kaggle datasets download -d sobhanmoosavi/us-accidents -p data/raw --unzip
python run_all.py
```

Then open **`outputs/index.html`** in a browser: one page with the result, the top-50 map and
list, the top-3 site sheets and the limitations.

Use `python -m pip`, not bare `pip`: if the environment has no pip of its own, `pip` can resolve to
another Python on the PATH and install the packages there.

### Run it for another state

Change one line in `config.yaml`, then rerun the pipeline:

```yaml
state: GA          # any two-letter code in the dataset's State column
```

```bash
python run_all.py
```

Virginia has its own profile under `state_profiles` (bounding box, Virginia Lambert projection,
VDOT as the traffic-count source). A state without a profile uses the `state_auto` rules (A31):
- the full state name comes from a built-in list;
- the bounding box is derived from the state's own records;
- distances use the US-wide Albers projection (EPSG:5070).

Ingest writes the state's own file (`accidents_<STATE>.parquet`); every later step overwrites `outputs/`
and `deck/`, so copy those first if you want to keep the Virginia run. The numbers, charts, maps,
dashboard and deck titles all follow the new state. The explanation written for Virginia in
`README.md` and `docs/` is not rewritten, so reread the deck's wording before presenting a
different state.

`python -m pytest` runs the tests: unit tests, the leakage tests, and a smoke test of the whole
pipeline on a synthetic 10k-row CSV. `python run_all.py --from-step eb` reruns from a later step.

Measured on a laptop with 8 cores and 8 GB RAM, CPU only:
ingestion of the 3 GB CSV **20 s**; whole pipeline **≈ 7 min** (414 s on a fresh run), most of it the negative binomial fits.

## How it works

| Step | What | Code |
|---|---|---|
| Ingest | Reads the CSV in chunks, keeps VA, parses mixed timestamps, drops 29,187 exact duplicate records (mostly Source1, 2020–22), writes the data-quality report | `src/ingest.py` |
| Sites | **Intersections:** junction-flagged, non-freeway accidents clustered with DBSCAN (eps 50 m, the elbow of the nearest-neighbour histogram). **Segments:** every other accident goes to road name × 500 m grid cell. Freeway interchanges stay with the freeway. Built from 2016–19 only. | `src/sites.py` |
| Model | Site × year panel including zero years. Poisson, then over-dispersion tests (Pearson, Cameron–Trivedi, likelihood-ratio test of α), then NB2. Separate models for intersections and segments, and for all vs severe accidents. | `src/features.py`, `src/model.py` |
| EB | HSM formula `w = 1/(1+αΣμ)`, `N_EB = wΣμ + (1−w)N`. Ranked by excess = N_EB − Σμ, with severe (Severity 4) excess weighted ×3 | `src/eb.py` |
| Validate | 2020–21 accidents are assigned to the frozen sites. Top-50 lists are compared by later accidents, Cheng & Washington tests, a site bootstrap, per-Source and per-year splits, and diagnostics of how the data changed | `src/validate.py` |
| Outputs | Maps, figures, site sheets, the deck | `src/report.py`, `src/deck.py` |

## Outputs

| File | Content |
|---|---|
| `outputs/index.html` | **Results dashboard: start here** (result, top-50 map and list, site sheets, limitations) |
| `outputs/maps/top50.html`, `outputs/figures/top50_map.png` | **Top-50 map** |
| `outputs/tables/eb_ranking.csv` | Full ranking: observed, predicted, w, N_EB, excess for every site |
| `outputs/tables/validation.csv`, `validation_bootstrap.csv`, `validation_tests.csv`, `validation_summary.md`, `outputs/figures/ranking_comparison.png` | **Comparison of the rankings on 2020–21** |
| `outputs/site_sheets/site_0[1-3]_*.pdf` | **One-page sheet for each of the top 3 sites** |
| `outputs/maps/sites.html`, `outputs/figures/sites_map.png`, `eps_choice.png`, `outputs/tables/sites_summary.csv` | Sites and the evidence for the grouping rules |
| `outputs/tables/model_fit.csv`, `model_coefficients.csv`, `model_choice.md`, `outputs/figures/mean_variance.png` | Poisson vs negative binomial |
| `outputs/tables/data_quality.csv`, `coverage_by_year_source.csv`, `location_drift.csv`, `top50_yearly_trend.csv` | Data coverage and drift |
| `deck/blackspots.pptx` | 15-slide deck |

## Results (Virginia)

- **19,413 sites** (4,313 intersections, 15,100 segments). Every 2016–19 accident is assigned to exactly one site.
- **The negative binomial model is clearly needed.** The variance is 5.6× (segments) and 4.7× (intersections) what Poisson allows. The likelihood-ratio test of α = 0 gives p ≈ 0, and α = 1.90 (segments) and 1.48 (intersections).
- **On 2020–21 accidents at each list's 50 sites** (best possible: 6,341):
  - EB weighted excess: 3,334
  - raw 2016–19 count: 3,447
  - EB expected count: 3,392
  - raw 2019 count: **4,806**

  EB vs raw 2016–19 is a **tie** (difference −113, 95% CI −190 to +229).
- **Honest result: the raw 2019-only list did best.** Diagnostics show why. The main 2016–19 data
  provider (Source2, 79% of records) **changed how it places accidents between 2018 and 2019**. In 2016
  it put 30% of its records on just 50 points; by 2019 that was 7%, and almost none of its 2019 points
  matched its 2016–17 points. Hotspots in 2016–18 were partly piles of snapped records that faded
  later. This is a change in how the data was generated, not regression to the mean, and it hurts
  every multi-year list.
- **Same window, like for like (post-hoc):** EB on 2019 alone caught 4,972 accidents in 2020–21 vs 4,806 for the raw 2019 count
  (+166, 95% CI −30 to +354; EB ahead in 69% of bootstrap samples). That is consistent with EB helping,
  but **not statistically conclusive**.
- The top 50 are mostly freeway stretches (42 of 50) in Northern Virginia. The top intersections are listed
  in `outputs/tables/top10_intersections.csv`.

Full generated verdict: [outputs/tables/validation_summary.md](outputs/tables/validation_summary.md).

## Limitations

- **No traffic volume.** Busy sites may rank high partly because they are busy.
- **Severity is not injury.** `Severity` measures traffic delay, and its scale differs by data provider. "Severe" here means Severity 4.
- **Data drift.** The provider mix and location conventions changed during 2016–2021, so the later-year test is biased (A27).
- **Sites exist only where accidents happened.** Zero-crash locations are missing from the "similar sites" group (A07).
- **Grid cells are a stand-in for road stretches.** They can split a hotspot in two. Map-matching to a road network is the next step.
- **28% of 2020–21 accidents** fell where no 2016–19 site existed.

## Project process

The project was built spec-first: [constitution](specs/constitution.md) → [requirements](specs/requirements.md)
→ [design](specs/design.md) → [tasks](specs/tasks.md) → code. Each function cites requirement IDs, and
a test enforces this.

- Assumptions: [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md)
- Design answer for an Indian state highway: [docs/DESIGN_ANSWER.md](docs/DESIGN_ANSWER.md)
- Verification against every requirement: [docs/VERIFICATION.md](docs/VERIFICATION.md)

## AI tools used

Claude Code (Claude Opus 5.5) was used as a coding assistant for the specs, the Python code, the tests,
the documentation and the slide generation, following my phase-by-phase plan. I set the project rules,
chose the state, defined what each phase had to produce, and ran and checked the pipeline myself.
