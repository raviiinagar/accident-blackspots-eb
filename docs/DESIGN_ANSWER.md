# Design answer: an Indian state highway with chainage and toll-plaza counts

*Brief, task 5: accidents are recorded by chainage, not GPS, and traffic is counted only at toll
plazas. What would you change?* (R7.1)

The Empirical Bayes logic stays the same: predict what a site *should* record from similar sites, mix
that with what it *did* record, rank by excess, and test on later years. Three things change: how
sites are located, how exposure is measured, and how the model is calibrated.

## 1. Locating accidents: chainage instead of GPS

- **Linear referencing.** Chainage (e.g. 12+300 = 12.3 km from the start) is already one-dimensional,
  which is *easier* than GPS clustering: a site is an interval on the route, not a cluster in 2-D. I
  would build a route table: route ID, carriageway, chainage start/end, and the chainage of every
  junction, bridge, toll plaza, town limit and change in lanes or median.
- **Segmentation.** Cut the route into *homogeneous* segments: break wherever the cross-section,
  speed limit, access control, terrain or traffic changes, then split long pieces into 0.5–1 km
  units. **Junctions** become their own sites: accidents within ±100 m of a junction's chainage.
- **Chainage error.** FIR/police chainage is often rounded to the nearest km stone, measured from
  a different origin after realignment, or recorded on the wrong carriageway. I would:
  (i) check the distribution of recorded metres (a pile-up at +000 shows rounding) and, where rounding
  is common, use segments of at least 1 km; (ii) map old chainages to new ones after
  realignments with a conversion table; (iii) run a sensitivity test that shifts every accident by
  ±200 m and re-ranks — sites that stay in the top list are robust; (iv) look up landmarks named in
  the FIR ("near X dhaba") to correct obvious errors.

## 2. Exposure: from toll plazas to every segment

- Toll plazas give vehicle counts by class (car, LCV, bus, truck, multi-axle) at a few points. Between two
  plazas, traffic changes at junctions and towns. Estimate segment AADT by:
  1. **Interpolation** between the plazas up- and downstream, weighted by distance;
  2. **Junction in/outflow factors** from short (e.g. 3-day, 24-hour) classified counts at major
     junctions, repeated each year on a rotation;
  3. **Growth factors** by vehicle class from the plaza time series, to bring every year to the
     same basis;
  4. **Seasonal factors** from the plazas' monthly data (harvest season, festivals, pilgrimage
     traffic).
- Free-moving two-wheelers and tractors are under-counted at plazas (exempt or using service roads),
  but they are a large share of crashes in India, so short manual counts are needed for them.
- With AADT, the model becomes `ln μ = β0 + β1·ln(AADT) + β2·ln(length) + road features`. This removes
  the main weakness of the US analysis, where busy sites rank high partly because they are busy.

## 3. Model and EB

- **Calibrate locally.** US/HSM safety performance functions do not transfer. Fit a negative binomial
  model on the state's own segments, using features such as carriageway (2-lane / 4-lane divided),
  paved shoulder, median openings per km, access density, roadside villages, terrain and curvature,
  and the share of trucks. Fit separate models for junctions and segments. If data is thin, start
  from an HSM/iRAP-style model and apply a calibration factor `C = Σ observed / Σ predicted`, then
  refit as data grows.
- **Severity.** Indian records do carry injury severity (fatal / grievous / minor / non-injury). This
  is better than US "Severity", which measures delay. Run EB separately for fatal+grievous crashes
  and weight them by the ratio of their economic costs (e.g. MoRTH/iRAP cost ratios).
- **Validation.** As in this project: rank on years 1–3, test on years 4–5, and compare with the
  "last year's count" list. Check for changes in recording practice (new software, a police
  re-organisation) the way the US data's provider change was checked here.

## 4. Better data from now on

- GPS and photos on every FIR through the police e-DAR/iRAD apps, plus a chainage field filled in
  from GPS, so the two can be checked against each other.
- Automatic traffic counters at major junctions, not only at toll plazas.
- A road inventory along chainage (from a survey vehicle or iRAP star-rating video), so that features
  exist for every segment, **including the ones with no crashes**. Without them, the US analysis could
  only use sites where accidents happened.
- An annual data-quality report like the one in this repository: records per police station per
  year, the share of records with chainage or GPS, and the share rounded to whole kilometres.
