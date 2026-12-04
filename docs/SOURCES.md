# Data sources

Required by constitution Art. 2.3 and R8.5. Only the sources listed here are used.

| Name | URL | Licence / terms | Accessed | Used by |
|---|---|---|---|---|
| US Accidents (2016–2023), file `US_Accidents_March23.csv` (Moosavi et al.) | https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents | CC BY-NC-SA 4.0 (non-commercial, share-alike, attribution) | 2026-12-03 via Kaggle CLI | R0–R6 (only rows with `State == "VA"`) |

Citations requested by the dataset authors:
- Moosavi, S., Samavatian, M. H., Parthasarathy, S., Ramnath, R. (2019). *A Countrywide Traffic Accident Dataset.* arXiv:1906.05409.
- Moosavi, S., Samavatian, M. H., Parthasarathy, S., Teodorescu, R., Ramnath, R. (2019). *Accident Risk Prediction based on Heterogeneous Sparse Data: New Dataset and Insights.* ACM SIGSPATIAL.

## Not used (documented extensions only)

| Name | Why it would help | Status |
|---|---|---|
| VDOT Traffic Volume (AADT) | Real exposure for the SPF (R5.3). | Not downloaded; extension. |
| OpenStreetMap road network (Geofabrik, ODbL) | Map-matching and linear referencing; zero-crash sites. | Not downloaded; next step. |

Map tiles in the interactive HTML maps are Esri World Street Map tiles (© Esri and its data
providers), loaded by the viewer's browser; no tile data is stored in this repository.
OpenStreetMap's own tile servers block pages opened from a local file, and CARTO tiles now need an
API key, so neither is used.

## Method references

- AASHTO (2010). *Highway Safety Manual*, Part B ch. 4 (network screening) and Part C appendix (EB method).
- Hauer, E. (1997). *Observational Before–After Studies in Road Safety.* Pergamon.
- Cheng, W., Washington, S. (2008). New criteria for evaluating methods of identifying hot spots. *Transportation Research Record* 2083.
- Cameron, A. C., Trivedi, P. K. (1990). Regression-based tests for overdispersion in the Poisson model. *J. Econometrics* 46.
