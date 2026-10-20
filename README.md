<<<<<<< HEAD
# yld-analysis



## Getting started

To make it easy for you to get started with GitLab, here's a list of recommended next steps.

Already a pro? Just edit this README.md and make it your own. Want to make it easy? [Use the template at the bottom](#editing-this-readme)!

## Add your files

* [Create](https://docs.gitlab.com/user/project/repository/web_editor/#create-a-file) or [upload](https://docs.gitlab.com/user/project/repository/web_editor/#upload-a-file) files
* [Add files using the command line](https://docs.gitlab.com/topics/git/add_files/#add-files-to-a-git-repository) or push an existing Git repository with the following command:

```
cd existing_repo
git remote add origin https://gitlab.com/Kr1szz/yld-analysis.git
git branch -M main
git push -uf origin main
```

## Integrate with your tools

* [Set up project integrations](https://gitlab.com/Kr1szz/yld-analysis/-/settings/integrations)

## Collaborate with your team

* [Invite team members and collaborators](https://docs.gitlab.com/user/project/members/)
* [Create a new merge request](https://docs.gitlab.com/user/project/merge_requests/creating_merge_requests/)
* [Automatically close issues from merge requests](https://docs.gitlab.com/user/project/issues/managing_issues/#closing-issues-automatically)
* [Enable merge request approvals](https://docs.gitlab.com/user/project/merge_requests/approvals/)
* [Set auto-merge](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)

## Test and Deploy

Use the built-in continuous integration in GitLab.

* [Get started with GitLab CI/CD](https://docs.gitlab.com/ci/quick_start/)
* [Analyze your code for known vulnerabilities with Static Application Security Testing (SAST)](https://docs.gitlab.com/user/application_security/sast/)
* [Deploy to Kubernetes, Amazon EC2, or Amazon ECS using Auto Deploy](https://docs.gitlab.com/topics/autodevops/requirements/)
* [Use pull-based deployments for improved Kubernetes management](https://docs.gitlab.com/user/clusters/agent/)
* [Set up protected environments](https://docs.gitlab.com/ci/environments/protected_environments/)

***

# Editing this README

When you're ready to make this README your own, just edit this file and use the handy template below (or feel free to structure it however you want - this is just a starting point!). Thanks to [makeareadme.com](https://www.makeareadme.com/) for this template.

## Suggestions for a good README

Every project is different, so consider which of these sections apply to yours. The sections used in the template are suggestions for most open source projects. Also keep in mind that while a README can be too long and detailed, too long is better than too short. If you think your README is too long, consider utilizing another form of documentation rather than cutting out information.

## Name
Choose a self-explaining name for your project.

## Description
Let people know what your project can do specifically. Provide context and add a link to any reference visitors might be unfamiliar with. A list of Features or a Background subsection can also be added here. If there are alternatives to your project, this is a good place to list differentiating factors.

## Badges
On some READMEs, you may see small images that convey metadata, such as whether or not all the tests are passing for the project. You can use Shields to add some to your README. Many services also have instructions for adding a badge.

## Visuals
Depending on what you are making, it can be a good idea to include screenshots or even a video (you'll frequently see GIFs rather than actual videos). Tools like ttygif can help, but check out Asciinema for a more sophisticated method.

## Installation
Within a particular ecosystem, there may be a common way of installing things, such as using Yarn, NuGet, or Homebrew. However, consider the possibility that whoever is reading your README is a novice and would like more guidance. Listing specific steps helps remove ambiguity and gets people to using your project as quickly as possible. If it only runs in a specific context like a particular programming language version or operating system or has dependencies that have to be installed manually, also add a Requirements subsection.

## Usage
Use examples liberally, and show the expected output if you can. It's helpful to have inline the smallest example of usage that you can demonstrate, while providing links to more sophisticated examples if they are too long to reasonably include in the README.

## Support
Tell people where they can go to for help. It can be any combination of an issue tracker, a chat room, an email address, etc.

## Roadmap
If you have ideas for releases in the future, it is a good idea to list them in the README.

## Contributing
State if you are open to contributions and what your requirements are for accepting them.

For people who want to make changes to your project, it's helpful to have some documentation on how to get started. Perhaps there is a script that they should run or some environment variables that they need to set. Make these steps explicit. These instructions could also be useful to your future self.

You can also document commands to lint the code or run tests. These steps help to ensure high code quality and reduce the likelihood that the changes inadvertently break something. Having instructions for running tests is especially helpful if it requires external setup, such as starting a Selenium server for testing in a browser.

## Authors and acknowledgment
Show your appreciation to those who have contributed to the project.

## License
For open source projects, say how it is licensed.

## Project status
If you have run out of energy or time for your project, put a note at the top of the README saying that development has slowed down or stopped completely. Someone may choose to fork your project or volunteer to step in as a maintainer or owner, allowing your project to keep going. You can also make an explicit request for maintainers.
=======
# Rainfall analysis and machine learning pipeline

This project builds a reproducible monthly rainfall data set and exploratory rainfall regression baselines for the supplied Sringeri and Sulya Excel reports. It addresses rainfall only. It does not process satellite imagery, classify invasive species, or make ecological intervention recommendations.

## Inputs and limitations

The only inputs are the two files in `data/`. Each has one worksheet, `RainfallConsolidatedReport`, with a report title, district/taluk/source metadata, and a `Year` column followed by Jan–Dec columns. The sheets name WRD-SMS as the source. There are entries for 2021–2026. Although the Excel headings do not state units, the official [Karnataka WRIS Rainfall Analytics](https://kwris.aciwrm.org/RainfallAnalytics.aspx) page offers `WRD-SMS` as its source and labels rainfall measures in `mm`; the workbook values are therefore treated as millimetres without conversion. The page marks the data provisional and subject to revision. Zero values are retained as recorded observations. Blank cells remain missing; no missing target values are imputed.

The supplied report has missing months, including a long gap for April–December 2023 in both locations, and an incomplete 2026 year. A monthly workbook value is interpreted as that month's total, but its completeness/reporting cutoff is undocumented. These issues constrain model evidence and can make a holdout too small or unrepresentative. Suspicious high positive values are retained and listed as requiring subject-matter review rather than automatically deleted; negative values are rejected.

## Setup and run

Use Python 3.10 or newer. The executed run used Python 3.14.7; compatible package minimums are listed in `requirements.txt`.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python scripts/train_rainfall.py
```

The same complete run is available as `python scripts/analyze_rainfall.py`; it additionally regenerates the EDA, temporal analysis, integration CSV, and comprehensive analysis report.

The pipeline writes cleaned data, feature exports, a JSON data-quality report, model metrics, chronological holdout predictions, fold-level CV results, plots, saved models, `outputs/training_report.md`, and `outputs/rainfall_analysis_report.md`. Original Excel files are never modified.

## Cleaning and feature definitions

The loader detects the `Year` header and month columns from the worksheet instead of assuming fixed data row numbers. It converts each populated year/month cell to a first-of-month timestamp. Identical duplicate location-month rows are collapsed; conflicting duplicate values stop the run for review. Each location is reindexed to its full monthly calendar. Empty cells are not treated as zeros. The unit source and provisional-data caveat are recorded in the quality report.

The feature export includes month/year, sine and cosine month encodings, rainfall lags at 1, 2, 3, 6, and 12 months, and 3- and 6-month prior rainfall means. Rolling summaries are shifted one month first and require a complete window. Features are computed independently per location over the actual monthly calendar. Missing prior rainfall remains missing and is handled inside the model pipeline using median imputation fit on each training fold; targets are never imputed.

## Models and validation

Each location is modelled separately. Candidates are a seeded Random Forest and RBF Support Vector Regressor. The small documented parameter grids are selected using expanding-window `TimeSeriesSplit`, with imputers and SVR scaling fitted inside each fold. The latest 12 calendar months form the final holdout; only observed targets in those months are scored. The holdout is not used to select parameters. This is a rolling one-month-ahead evaluation: a prediction later within the holdout can use actual rainfall from an earlier holdout month once observed. It is not a fixed-origin 12-month forecast. Seasonal-naive (12-month lag) and persistence (1-month lag) predictions are included wherever the needed prior observation exists. A run with inadequate history leaves metrics empty rather than reporting training scores as test performance.

Metrics include MAE and RMSE in mm; R² is NaN when fewer than two nonconstant test observations make it undefined. Holdout and cross-validation rows are distinguished. Cross-validation folds split ordered observed target rows; because missing months are omitted from model fitting, folds contain 12 observations but can span different calendar durations. The report records each validation range. A very short or gappy series cannot support claims of reliable generalization; even a favorable holdout is exploratory.

## Files

- `outputs/cleaned_rainfall.csv`: one chronological row per calendar month and location, with observed rainfall and quality/unit markers.
- `outputs/rainfall_features.csv`: modelling features.
- `outputs/rainfall_monthly_features.csv`: join-friendly location/year/month/date export with observed value, valid prior features, and quality flags. Predictions are never written into the observed-rainfall field.
- `outputs/data_quality_report.json`: coverage, counts, gaps, duplicate handling, and assumptions.
- `outputs/model_metrics.csv`, `outputs/holdout_predictions.csv`, `outputs/cross_validation_results.csv`: evaluation artifacts.
- `outputs/eda/`: workbook/unit source audit, coverage, complete versus partial annual totals, month profiles, and matched-period tables.
- `outputs/analysis/`: exact-calendar autocorrelation, lag relationships, prior three/six-month accumulations, seasonal totals, and the future-integration-ready `rainfall_monthly_integration.csv`. Observations and predictions are kept separate; this export contains observed values and features only.
- `outputs/plots/`: historical series, missingness/coverage, monthly distributions, holdout comparisons, residuals, temporal diagnostics, feature importance, and model comparison (available figures depend on whether models can be fit).
- `outputs/rainfall_analysis_report.md`: integrated data audit, EDA, temporal, fold-level, holdout, baseline, limitations, and plot results.
- `models/`: joblib holdout-trained model bundles with feature ordering, date span, hyperparameters, validation method, data fingerprint, and dependency versions.

Use `src.inference.predict(model_path, feature_rows)` to reload a bundle and obtain predictions in mm. Models are fitted only on the pre-holdout data; the holdout is reserved for the recorded evaluation. A separate all-data deployment fit has not been created.

## Tests and reproducibility

Run `pytest -q`. Tests cover workbook parsing, gaps, duplicate behavior, unit-preserving zero behavior, location separation, feature alignment/leakage, metric behavior, and prediction shape. Random Forest uses seed 42. Compatible dependency minimums are specified in `requirements.txt`; exact versions used for training are saved with each model. The training data SHA-256 fingerprint is saved with each model.

## Mathematical implementation and usage guide

See [`docs/rainfall_mathematical_implementation.tex`](docs/rainfall_mathematical_implementation.tex) for the mathematical definitions of the features, imputation and scaling, Random Forest, RBF-SVR, baselines, chronological validation, and evaluation metrics. It also documents the actual run results and shows training and inference commands. Compile it from the project root with:

```bash
pdflatex -interaction=nonstopmode -halt-on-error docs/rainfall_mathematical_implementation.tex
pdflatex -interaction=nonstopmode -halt-on-error docs/rainfall_mathematical_implementation.tex
```

The second pass fills the table of contents. To use a trained bundle from Python, import `predict` from `src.inference` and pass a model path plus a DataFrame containing the recorded feature columns. It returns rainfall predictions in mm.

## Separate official IMD rainfall ingestion

The WRD-SMS Sringeri/Sulya workbooks remain the primary modelling dataset. IMD observations are ingested by a separate path and are never implicitly joined into the existing Random Forest/SVR training tables. Consult [`docs/imd_data_acquisition_report.md`](docs/imd_data_acquisition_report.md) for the source audit, actual network failures, local download procedure, units, limitations, and exact commands. The current source inventory and field definitions are in `outputs/imd/source_catalogue.csv` and `outputs/imd/data_dictionary.md`.

After downloading official files manually, put untouched originals under `data/official/imd/incoming/`. First inventory a NWDP file without assuming its schema:

```bash
python scripts/ingest_imd_rainfall.py inspect-csv data/official/imd/incoming/rainfall_districtwise_daily_imd.csv
```

Only after reviewing its real headers, source metadata, date coverage, unit, and missing-value convention, ingest with explicit source columns. See the acquisition report for full example syntax. District/state-level rows remain at their native level and are never assigned to a taluk. If the district-wise file contains station rows, verify station identifiers and coordinates before any site mapping. IMD gridded daily data is in mm according to its official source; extraction requires verified coordinates and explicit binary byte order and uses the nearest 0.25-degree cell center without interpolation. The grid cell is an areal estimate, not a gauge reading. Comparison plots are emitted only for matched complete monthly totals and retain the spatial-support caveat.

The NWDP dataset page and both CSV resource links were inspected, but the available web retrieval tool could not return `text/csv`, and shell access could not resolve the host. No NWDP file was downloaded, and no new source result is claimed. Run `python -m pytest -q` to execute the added date, missing-value, unit, source-separation, and duplicate-key tests along with the original project tests.
>>>>>>> d7c1c7a (Add temporal analysis module and associated tests)
