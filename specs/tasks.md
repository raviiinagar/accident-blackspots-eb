# Tasks — Case 3: Accident blackspots (VA)

Derived from [design.md](design.md). Format: `T<nn> title — Req — Files — Done when`.
Each task is ≤ ~1–2 h and ends with a passing test or a visible artefact.

## M0 Setup
- [x] T00 Environment and config — Req: R9.2, R8.1 — Files: config.yaml, src/config.py, requirements.txt, tests/test_config.py — Done when: `load_config()` returns all keys; `require_years` raises on out-of-period rows (test passes).

## M1 Data
- [x] T01 Chunked read + state filter + missing-file error — Req: R0.1 — Files: src/ingest.py, tests/test_ingest.py — Done when: synthetic two-state CSV yields only VA rows; missing file raises with Kaggle command.
- [x] T02 Time parsing + cleaning + dedup — Req: R0.2, R0.3 — Files: src/ingest.py, tests/test_ingest.py — Done when: mixed formats parse; bbox/missing/dup counts correct on toy data.
- [x] T03 Persist parquet + data-quality report + per-year-by-Source figure — Req: R0.4, R0.5 — Files: src/ingest.py, src/report.py — Done when: `data/interim/accidents_VA.parquet`, `outputs/tables/data_quality.csv`, `outputs/figures/accidents_per_year_by_source.png` exist; ID unique.

## M2 Sites
- [x] T04 Projection, road key, road class — Req: R1.1, R1.3 AC2, R5.1 — Files: src/sites.py, tests/test_sites.py — Done when: 100 m test, I-95 variants test, class regex test pass.
- [x] T05 Intersection DBSCAN + eps plot + snapping — Req: R1.2, R1.4 — Files: src/sites.py, src/report.py — Done when: 30 m/300 m test passes; `eps_choice.png` exists.
- [x] T06 Grid segments + one-site-per-accident + attributes — Req: R1.3, R1.4, R1.5 — Files: src/sites.py — Done when: `sites.parquet`, `accident_site_map.parquet` written; uniqueness test passes.
- [x] T07 Site map + summary — Req: R1.6 — Files: src/report.py — Done when: `sites.html`, `sites_map.png`, `sites_summary.csv` exist.

## M3 Model
- [x] T08 Site-year panel with zeros + county groups — Req: R2.1, R2.2 — Files: src/features.py, tests/test_features.py — Done when: rows = sites × 4; sums match.
- [x] T09 Poisson + dispersion tests + NB2 + decision — Req: R2.3–R2.5 — Files: src/model.py, tests/test_model.py — Done when: synthetic NB data → NB chosen; Poisson data → Poisson; tables written.
- [x] T10 Predictions + mean–variance plot + model_choice.md — Req: R2.4 AC2, R2.5 AC3, R2.6 — Files: src/model.py — Done when: Σμ ≈ Σy within 1%; figure and md exist.

## M4 Empirical Bayes
- [x] T11 EB formulas + severity weighting — Req: R3.1, R3.2 — Files: src/eb.py, tests/test_eb.py — Done when: hand example and α = 0 tests pass.
- [x] T12 Ranking, sensitivity, rank flips — Req: R3.2 AC3, R3.3, R3.4 — Files: src/eb.py — Done when: `eb_ranking.csv`, `severity_sensitivity.csv`, `rank_flips.csv/.md` exist; order test passes.

## M5 Validation
- [x] T13 Assign V accidents to frozen sites — Req: R4.1 — Files: src/validate.py, tests/test_validate.py — Done when: toy assignment test passes; unassigned share reported.
- [x] T14 Four lists, metrics, SCT/MCT/TRDT — Req: R4.2, R4.3 — Files: src/validate.py — Done when: `validation.csv` written; MCT/TRDT toy test passes.
- [x] T15 Bootstrap CI, per-Source, COVID, verdict, figure — Req: R4.4–R4.7 — Files: src/validate.py, src/report.py — Done when: deterministic bootstrap test passes; `validation_summary.md`, `ranking_comparison.png` exist.

## M6 Outputs
- [x] T16 Top-50 maps — Req: R6.1 — Files: src/report.py — Done when: `top50.html`, `top50_map.png` exist.
- [x] T17 Site sheets top 3 — Req: R6.3, R5.2 — Files: src/report.py — Done when: 3 one-page PDFs in `outputs/site_sheets/`.
- [x] T22 Results dashboard — Req: R6.4 — Files: src/dashboard.py, run_all.py, tests/test_dashboard.py — Done when: `outputs/index.html` shows the headline numbers from `validation.csv` and every local link resolves.

## M7 Packaging
- [x] T18 run_all.py + leakage/traceability/smoke tests — Req: R8.3, R9.1, R9.3 — Files: run_all.py, tests/test_leakage.py, tests/test_traceability.py, tests/test_smoke.py — Done when: `pytest` green; smoke < 2 min.
- [x] T19 Deck — Req: R8.4, R5.2, R7.1 AC2 — Files: src/deck.py, tests/test_deck.py — Done when: 12–15 slides; headline numbers match tables.
- [x] T20 Docs — Req: R7.1, R8.2, R8.5 — Files: README.md, docs/DESIGN_ANSWER.md, docs/SOURCES.md, docs/ASSUMPTIONS.md — Done when: all exist; README ≤ 4 commands.
- [x] T21 Final verification — Req: all — Files: docs/VERIFICATION.md — Done when: every AC marked PASS/FAIL with evidence.

## Traceability matrix

| Req | Tasks | | Req | Tasks |
|---|---|---|---|---|
| R0.1 | T01 | | R3.1 | T11 |
| R0.2 | T02 | | R3.2 | T11, T12 |
| R0.3 | T02 | | R3.3 | T12 |
| R0.4 | T03 | | R3.4 | T12 |
| R0.5 | T03 | | R4.1 | T13 |
| R1.1 | T04 | | R4.2 | T14 |
| R1.2 | T05 | | R4.3 | T14 |
| R1.3 | T04, T06 | | R4.4–R4.7 | T15 |
| R1.4 | T05, T06 | | R5.1 | T04, T08 |
| R1.5 | T06 | | R5.2 | T17, T19, T20 |
| R1.6 | T07 | | R5.3 | T20 (doc only) |
| R2.1 | T08 | | R6.1 | T16 |
| R2.2 | T08 | | R6.2 | T15 |
| R2.3–R2.5 | T09 | | R6.3 | T17 |
| R2.6 | T10 | | R6.4 | T22 |
| | | | R7.1 | T19, T20 |
| R8.1 | T00 | | R8.2, R8.5 | T20 |
| R8.3 | T18 | | R8.4 | T19 |
| R9.1, R9.3 | T00, T18 | | R9.2 | T00 |

Every requirement R0.1–R9.3 maps to at least one task.
