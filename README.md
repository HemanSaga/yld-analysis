# YLD: rainfall analytics + Sentinel-2 arecanut / Yellow Leaf Disease mapping

This repository holds one merged pipeline for Sringeri and Sulya taluks, Karnataka. It has two sub-systems.

| Folder | What it does | Details |
|---|---|---|
| `rainfall analysis/` | Cleans the WRD-SMS monthly rainfall workbooks without imputing missing months. Runs EDA and temporal analysis, builds calendar-exact lag and accumulation features, and evaluates RF/SVR against persistence and seasonal-naive baselines (time-series CV plus a 12-month hold-out). It also has a separate IMD ingestion path. | [rainfall analysis/README.md](rainfall%20analysis/README.md) |
| `sentinel-2 mappings/` | Builds Sentinel-2 composites and 15 indices, maps arecanut plantations (RF/SVM/AdaBoost), derives YLD-risk labels and risk maps, and forecasts next-month NDRE. | [sentinel-2 mappings/README.md](sentinel-2%20mappings/README.md) |

## How the two are merged

```
WRD-SMS workbooks ──► rainfall analysis ──► rainfall_monthly_integration.csv ──┐
                                        └─► cleaned_rainfall.csv (figures) ────┤
Sentinel-2 / DEM / WorldCover / ERA5 / GEE points ──► sentinel-2 mappings ◄────┘
                                                      (gauge features in the next-month NDRE regression)
```

- `s2yld.weather.load_gauge_features()` reads four columns from the rainfall stage's integration export: month total, previous month, prior 3-month sum and prior 6-month sum.
- `s2yld.features.regression_frame(..., gauge=...)` joins them on the **origin** month only, never the target month, so no future rainfall leaks in. Missing gauge months stay NaN and are median-imputed inside each training fold.
- Every training run also fits the models **without** gauge features and writes `outputs/sringeri/tables/regression_metrics_gauge_ablation.csv`. The per-taluk `report.md` shows the comparison.
- The gauge series has one value per taluk per month, so it is not used in the spatial YLD-risk classifier, where it would be constant.

**Current result:** with the present gauge record, the gauge features do not improve the NDRE forecast. RF MAE moves from 0.0281 to 0.0287, AdaBoost is unchanged, and SVR degrades from 0.0308 to 0.0554. The April–December 2023 gap leaves 36–55% of training rows without gauge values. Use `--rainfall-features off` to train without them.

## Run

```bash
python run_pipeline.py                                   # rainfall stage, then Sentinel-2 train,maps,report (both taluks)
python run_pipeline.py --stage rainfall                  # rainfall only
python run_pipeline.py --stage sentinel --aoi sringeri --sentinel-step train,report
python run_pipeline.py --sentinel-step all               # also (re)build imagery, ancillary layers and plantation maps
python run_pipeline.py --rainfall-features off           # Sentinel-2 regression without gauge features
```

Each stage runs in its own folder with that folder's virtual environment: `sentinel-2 mappings/.venv` for Sentinel-2, and the repository `.venv` for rainfall. Set them up as described in each sub-README. Sentinel-2 imagery is cached under `sentinel-2 mappings/data/imagery/`, so the default run needs no network.

## Tests

```bash
(cd "rainfall analysis" && ../.venv/bin/python -m pytest -q)
(cd "sentinel-2 mappings" && .venv/bin/python -m pytest -q)   # includes the gauge-join tests
```
