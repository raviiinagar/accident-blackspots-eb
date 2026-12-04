# Project Constitution — Case 3: Which accident blackspots should we fix first?

These rules are **non-negotiable**. They outrank the requirements, the design, the tasks and any
AI assistant's suggestion. If a later document or a piece of code conflicts with this file, this
file wins and the other must be fixed.

Changing a rule requires an entry in the [Amendment log](#amendment-log) at the bottom, with the
date, the rule changed and the reason. Silent changes are not allowed.

---

## Article 1 — Spec-driven development

1.1 Every piece of code traces to at least one requirement ID in `specs/requirements.md`
    (format `R<group>.<n>`, e.g. `R2.3`).

1.2 No code is written without a task in `specs/tasks.md` (format `T<nn>`). Each task lists the
    requirement IDs it satisfies, the files it touches and a verifiable "done when".

1.3 Order of work is fixed: `constitution.md` → `requirements.md` → `design.md` → `tasks.md` →
    implementation, one task at a time.

1.4 If implementation needs to deviate from `specs/design.md`, stop, propose a spec change, update
    the spec, then implement. Code never leads the spec.

1.5 `specs/tasks.md` ends with a traceability matrix (requirement ID → task IDs). Every
    requirement is covered by at least one task.

## Article 2 — Data

2.1 The only primary data source is the Kaggle dataset **"US Accidents (2016–2023)"**
    (`sobhanmoosavi/us-accidents`, file `US_Accidents_March23.csv`).

2.2 Only records for **one state, Virginia (`VA`)**, are used. The state is set once in
    `config.yaml` (`state`) and is never hard-coded elsewhere.

2.3 Any additional data (e.g. road network, county boundaries, traffic volume) must be legally
    downloadable and is listed in `docs/SOURCES.md` with: name, URL, licence/terms, date accessed,
    and which requirement uses it. Unlisted data must not be used.

2.4 Raw data in `data/raw/` is read-only. Derived data goes to `data/interim/` and
    `data/processed/`. No data files are committed to git.

## Article 3 — Assumptions

3.1 Every unclear point is resolved by writing an assumption to `docs/ASSUMPTIONS.md` and
    continuing. We never block waiting for clarification.

3.2 Each assumption has: **ID** (`A<nn>`), **assumption**, **reason**, **impact** (what changes if
    it is wrong). Code or specs that depend on an assumption cite its ID.

## Article 4 — No leakage

4.1 Model fitting, Empirical Bayes estimation and site ranking use accidents from
    **2016–2019 only**.

4.2 Accidents from **2020–2021** are read **only in the validation step** (`src/validate.py`).
    Years after 2021 are not used for fitting, ranking or validation.

4.3 Site definitions (clustering, segmentation, site attributes) are built from 2016–2019
    accidents only, so that future accidents cannot create or shape a site.

4.4 Year windows come from `config.yaml` (`years.fit`, `years.validate`), never from literals in code.

4.5 This rule is **enforced by automated tests**: at minimum, a test asserts that no row with
    `year >= 2020` reaches model fitting, EB or ranking. A failing leakage test blocks all results.

## Article 5 — Reproducibility

5.1 All tunable values (state, years, distance thresholds, severity weights, seeds, paths) live in
    a single file: `config.yaml`. Magic numbers in code are not allowed.

5.2 Every random process (clustering tie-breaks, bootstrap, sampling) uses a seed from
    `config.yaml`.

5.3 The whole pipeline — from a fresh clone to all tables, figures, maps, site sheets and the
    deck — runs with **fewer than 5 commands (≤ 4)** documented in `README.md`
    (the brief says "under 5 commands").

5.4 Dependencies are pinned in `requirements.txt`. Outputs are regenerable; nothing in `outputs/`
    is edited by hand.

## Article 6 — Honest evaluation

6.1 Results are reported whether they are positive, negative or ambiguous. If Empirical Bayes does
    not beat the raw-count ranking, we say so and explain why.

6.2 Headline comparisons carry uncertainty: confidence intervals (e.g. bootstrap 95% CI) or an
    equivalent measure.

6.3 Data-coverage caveats are stated explicitly, including changes in data `Source` over years,
    reporting coverage drift, and the COVID-19 effect on 2020–2021 traffic.

6.4 The absence of traffic volume (exposure) and how it is handled is stated as a limitation
    wherever rankings are presented.

6.5 Countermeasure suggestions are labelled as hypotheses for field inspection, not conclusions.

## Article 7 — AI usage disclosure

7.1 The README section "AI tools used" states which AI tools were used and where (as the brief asks).

7.2 The README is the single place for this disclosure.

7.3 The author must be able to explain every line submitted. Anything that cannot be explained is
    rewritten or removed.

## Article 8 — Technology stack

8.1 **Python 3.11.**

8.2 Allowed libraries: pandas, pyarrow, numpy, scikit-learn, statsmodels, geopandas, shapely,
    folium, matplotlib, python-pptx, pytest (plus their own dependencies, and `pyyaml` to read
    `config.yaml`). Adding any other library requires an amendment to this article.

8.3 **CPU only.** The pipeline must run on an ordinary laptop without a GPU.

## Article 9 — Code style

9.1 Logic lives in small, pure functions in `src/` (inputs in, outputs out; file I/O kept at the
    edges in thin wrapper functions).

9.2 Notebooks are for exploration only. No result in the report or deck may depend on a notebook.

9.3 All public functions have type hints and a docstring that cites the requirement ID(s) they
    implement, e.g. `"""Assign accidents to intersection clusters. Implements R1.2, R1.3."""`

9.4 Tests live in `tests/` and run with `pytest`. Each task's "done when" is a passing test or a
    visible artefact in `outputs/`.

---

## Directory contract

| Path | Purpose |
|---|---|
| `specs/` | constitution, requirements, design, tasks |
| `docs/` | ASSUMPTIONS.md, SOURCES.md, VERIFICATION.md, written design answer |
| `src/` | pipeline code (pure functions) |
| `tests/` | pytest tests, including the leakage test |
| `data/raw/` | original Kaggle CSV (read-only, git-ignored) |
| `data/interim/` | state-filtered parquet and intermediate tables (git-ignored) |
| `data/processed/` | sites, site-year panel, model inputs (git-ignored) |
| `outputs/figures/` | static charts (PNG) |
| `outputs/maps/` | interactive maps (HTML) |
| `outputs/site_sheets/` | one-page sheets for the top-3 sites |
| `outputs/tables/` | CSV / Markdown result tables |
| `deck/` | 12–15 slide presentation |
| `config.yaml` | the single source of all parameters |

## Amendment log

| Date | Article | Change | Reason |
|---|---|---|---|
| 2026-12-03 | — | Constitution created | Phase 0 |
| 2026-12-03 | 5.3 | "≤ 5 commands" → "fewer than 5 (≤ 4)" | Brief says "under 5 commands"; ≤ 5 would allow 5 (A19). |
| 2026-12-03 | 8.1 | Results produced with Python 3.11.16 in a uv-managed venv | Machine had 3.12 only; 3.11 installed project-locally to comply. |
| 2026-12-03 | 8.2 | `kaggle` CLI added for the download step only; `scipy`/`pyproj` used directly (dependencies of statsmodels/geopandas); geopandas/shapely allowed but unused | Download needs the CLI; projection is simpler with pyproj. |
| 2026-12-03 | 4 | Clarified: R4.8 post-hoc analyses may read validation data inside `validate.py` only and never change the frozen ranking | Needed to explain an unexpected validation result honestly. |
| 2026-12-04 | 7 | Per-file AI log replaced by an "AI tools used" disclosure in the README and deck | The brief asks only which AI tools were used and where. |
| 2026-12-05 | 7.2 | Disclosure kept in the README only, removed from the deck appendix | One place to keep it current. |
