# Validation verdict (generated from outputs/tables/validation*.csv)

Rankings were built from 2016–2019 only and frozen. Accidents in 2020–2021 were assigned to the same sites; 28.2% of 2020–21 accidents fell on locations that had no site in 2016–19 and count for no list.

| List (top 50) | 2020–21 accidents | 95% CI | severity-weighted | excess vs expected | % of best possible |
|---|---|---|---|---|---|
| EB weighted excess | 3334 | 2746–4201 | 3524 | 2186 | 53% |
| Raw count 2016-19 | 3447 | 2719–4168 | 3637 | 2290 | 54% |
| Raw count 2019 | 4806 | 4059–5653 | 5082 | 3836 | 76% |
| EB expected (N_EB) | 3392 | 2764–4196 | 3578 | 2219 | 53% |
| EB weighted excess, 2019 only (post-hoc) | 4972 | 4147–5689 | 5258 | 4005 | 78% |
| EB expected, 2019 only (post-hoc) | 4864 | 4186–5637 | 5128 | 3798 | 77% |
| Oracle (best possible) | 6341 | — | — | — | 100% |

- **EB weighted excess vs Raw count 2016-19:** the EB list had 113 fewer 2020–21 accidents (95% CI of the difference -190 to 229; the 95% CI includes 0; EB higher in 62% of bootstrap samples).
- **EB weighted excess vs Raw count 2019:** the EB list had 1472 fewer 2020–21 accidents (95% CI of the difference -2072 to -746; the 95% CI excludes 0; EB higher in 0% of bootstrap samples).
- **EB weighted excess vs EB expected (N_EB):** the EB list had 58 fewer 2020–21 accidents (95% CI of the difference -289 to 210; the 95% CI includes 0; EB higher in 52% of bootstrap samples).

## Reading the result

- **On raw future counts the EB excess list did NOT beat the 2016–19 raw-count list.** This is expected in part: excess ranks sites by how far they exceed similar sites, so it deliberately passes over busy sites whose high counts are *normal for their type* — those sites still record many accidents later. The like-for-like predictor of future counts is the EB expected count (list 'EB expected (N_EB)').
- EB expected (N_EB) list: 3392 vs raw 2016–19 3447 — EB and the 4-year raw count pick almost the same busy sites, so they perform alike.
- **The raw 2019-only list did best (4806).** The brief expects the opposite (one year carries the most luck). The post-hoc diagnostics below show why it happened here.
- **Excess in 2020–21** (observed minus the model's expectation rescaled to 2020–21 coverage): EB list 2186 vs raw 2016–19 2290 vs raw 2019 3836.
- Cheng & Washington tests — method consistency (same sites in top 50 when re-applied to 2020–21; higher is better): EB weighted excess 13, Raw count 2016-19 16, Raw count 2019 21, EB expected (N_EB) 17, EB weighted excess, 2019 only (post-hoc) 23, EB expected, 2019 only (post-hoc) 22. Total rank differences (lower is better): EB weighted excess 153,293, Raw count 2016-19 47,263, Raw count 2019 11,025, EB expected (N_EB) 40,520, EB weighted excess, 2019 only (post-hoc) 30,816, EB expected, 2019 only (post-hoc) 7,114.

## Coverage, data sources and COVID-19

- The data provider mix flips: Source2 supplied 79% of 2016–19 records but 27% of 2020–21; statewide records per year rose from 19,921 to 48,632. Growth in coverage is not real growth in crashes, and it is not even across roads: a provider that reports more freeway incidents favours lists rich in freeway cells.
- Source1 only: EB excess 1410, raw 2016–19 1443, raw 2019 1655, EB expected 1428.
- Source2 only: EB excess 1909, raw 2016–19 1990, raw 2019 3121, EB expected 1950.
- 2020 only: EB excess 1540, raw 2016–19 1598, raw 2019 2390, EB expected 1576.
- 2021 only: EB excess 1794, raw 2016–19 1849, raw 2019 2416, EB expected 1816.
- 2020 traffic fell under COVID-19 restrictions; if the ordering of lists is the same in 2020 alone and 2021 alone, the conclusion does not hinge on the COVID year.
- No traffic volume was used: part of any site's excess may be unmeasured traffic.
- 'Severe' = Severity 4. Severity measures impact on traffic (delay), not injury, and its scale differs by data source, so severity-weighted totals inherit the source change.

## Why did the 2019-only list win? (post-hoc diagnostics, R4.8)

- Top-50 by Raw count 2016-19, accidents per year 2016–2021: 1,220, 3,217, 3,008, 1,834, 1,598, 1,849.
- Top-50 by Raw count 2019, accidents per year 2016–2021: 542, 1,487, 1,886, 2,762, 2,390, 2,416.
- Top-50 by EB weighted excess, accidents per year 2016–2021: 1,211, 3,245, 3,045, 1,774, 1,540, 1,794.
- Statewide (all records): 6,473, 20,709, 26,890, 25,612, 37,178, 60,085.
- Source2 (79% of 2016–19 data) changed how it places accidents: the share of its records on its 50 most-used points fell 30% (2016) → 15% (2017) → 10% (2018) → 7% (2019) → 11% (2020) → 9% (2021); the share at points it already used in the first two years fell to 46% (2018), 1% (2019), 1% (2020), 1% (2021).
- Reading: in 2016–18 many records were snapped to a few reference points, inflating counts at those sites; from 2019 they are spread out. The 2016–19 lists (raw and EB alike) inherit the old piles, which fade after 2018; the 2019 list is built on the new convention, which continues into 2020–21. This is a **data-generation change, not regression to the mean**, and it penalises every multi-year method.
- Same-window test — EB weighted excess, 2019 only (post-hoc): 4972 2020–21 accidents vs raw 2019 4806; difference +166 (95% CI -30 to 354; EB higher in 69% of bootstrap samples).
- Same-window test — EB expected, 2019 only (post-hoc): 4864 2020–21 accidents vs raw 2019 4806; difference +58 (95% CI -118 to 292; EB higher in 62% of bootstrap samples).
- Practical consequence: before funding, rebuild sites on data with one consistent location convention (2019 onward) and confirm candidates by site visit.