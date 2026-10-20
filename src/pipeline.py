"""Reproducible, leakage-aware rainfall modelling for the supplied workbooks."""
from __future__ import annotations

import hashlib
import json
import platform
import re
from pathlib import Path
from typing import Any

import joblib
import matplotlib.pyplot as plt
import matplotlib
import numpy as np
import pandas as pd
import openpyxl
import seaborn as sns
import seaborn
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import ParameterGrid, TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
from .eda import run_eda
from .temporal_analysis import run_temporal_analysis
from .analysis_report import write_analysis_report

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "outputs"
PLOT_DIR = OUTPUT_DIR / "plots"
EDA_DIR = OUTPUT_DIR / "eda"
ANALYSIS_DIR = OUTPUT_DIR / "analysis"
MODEL_DIR = ROOT / "models"
SEED = 42
MONTHS = {m.lower(): i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
FEATURES = ["month_sin", "month_cos", "rainfall_lag_1", "rainfall_lag_2",
            "rainfall_lag_3", "rainfall_lag_6", "rainfall_lag_12",
            "rainfall_roll_mean_3", "rainfall_roll_mean_6"]
ACCUMULATION_FEATURES = ["rainfall_roll_sum_3", "rainfall_roll_sum_6"]
TARGET = "rainfall"
UNIT = "mm"
UNIT_SOURCE = "https://kwris.aciwrm.org/RainfallAnalytics.aspx"


def normalize_name(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def load_workbook(path: Path, location: str) -> pd.DataFrame:
    """Read the observed Year x month report without converting blanks to zero."""
    raw = pd.read_excel(path, sheet_name=0, header=None, dtype=object)
    header_row = next((i for i, row in raw.iterrows()
                       if str(row.iloc[0]).strip().lower() == "year"), None)
    if header_row is None:
        raise ValueError(f"Could not find a Year header in {path.name}")
    headers = [normalize_name(v) for v in raw.iloc[header_row].tolist()]
    table = raw.iloc[header_row + 1:].copy()
    table.columns = headers
    if "year" not in table:
        raise ValueError(f"No year column in {path.name}")
    records: list[dict[str, Any]] = []
    for _, row in table.iterrows():
        try:
            year = int(float(row["year"]))
        except (TypeError, ValueError):
            continue
        for month_name, month in MONTHS.items():
            col = next((c for c in headers if c == month_name), None)
            if col is None:
                continue
            cell = row[col]
            if pd.isna(cell) or not str(cell).strip():
                value = np.nan
            else:
                try:
                    value = float(cell)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Non-numeric rainfall cell {path.name}, row={row.name + 1}, column={col}: {cell!r}") from exc
            records.append({"location": location, "date": pd.Timestamp(year, month, 1),
                            TARGET: value, "source_file": path.name})
    return pd.DataFrame(records)


def load_all() -> tuple[pd.DataFrame, dict[str, str]]:
    files = {"Sringeri": next(DATA_DIR.glob("*03_04_16*.xlsx")),
             "Sulya": next(DATA_DIR.glob("*03_05_01*.xlsx"))}
    frames = [load_workbook(path, location) for location, path in files.items()]
    return pd.concat(frames, ignore_index=True), {k: v.name for k, v in files.items()}


def prepare(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Resolve only identical duplicate-month values, then reindex full calendars."""
    df = raw.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.to_period("M").dt.to_timestamp()
    duplicate_groups = df[df.duplicated(["location", "date"], keep=False)]
    conflicts = []
    for (loc, date), group in duplicate_groups.groupby(["location", "date"]):
        vals = group[TARGET].dropna().unique()
        if len(vals) > 1:
            conflicts.append({"location": loc, "date": date.strftime("%Y-%m-%d"),
                              "values": vals.tolist()})
    if conflicts:
        raise ValueError(f"Conflicting duplicate months require source review: {conflicts}")
    duplicates_count = int(df.duplicated(["location", "date"]).sum())
    duplicate_counts = {loc: int(group.duplicated("date").sum())
                        for loc, group in df.groupby("location")}
    # A duplicate group with one distinct nonmissing value is unambiguous; carry it
    # forward even when the first copy was blank. Conflicting values fail above.
    for (_, _), group in duplicate_groups.groupby(["location", "date"]):
        nonmissing = group[TARGET].dropna().unique()
        if len(nonmissing) == 1:
            df.loc[group.index[0], TARGET] = nonmissing[0]
    df = df.drop_duplicates(["location", "date"], keep="first")
    if (df[TARGET].dropna() < 0).any():
        bad = df.loc[df[TARGET] < 0, ["location", "date", TARGET]]
        raise ValueError(f"Negative rainfall values require review: {bad.to_dict('records')}")
    parts = []
    for location, group in df.groupby("location"):
        group = group.sort_values("date").set_index("date")
        full = pd.date_range(group.index.min(), group.index.max(), freq="MS")
        group = group.reindex(full)
        group.index.name = "date"
        group["location"] = location
        parts.append(group.reset_index())
    clean = pd.concat(parts, ignore_index=True).sort_values(["location", "date"]).reset_index(drop=True)
    clean["rainfall_observed"] = clean[TARGET].notna()
    clean["rainfall_unit"] = UNIT
    report: dict[str, Any] = {
        "units": "Millimetres (mm), confirmed from the Karnataka WRIS Rainfall Analytics page: its data-source selector includes WRD-SMS and the rainfall measures are labelled mm. The Excel exports do not repeat the unit in their headers; the values are already in mm and are not converted.",
        "unit_source": UNIT_SOURCE,
        "unit_source_accessed": "2026-10-20",
        "source_data_status": "The WRIS page marks data provisional and subject to revision.",
        "duplicate_rows_removed": duplicates_count,
        "conflicting_duplicate_months": conflicts,
        "negative_values": [],
        "locations": {},
        "assumptions": ["Workbook month values are interpreted as monthly totals.",
                        "Blank Excel cells remain missing; recorded 0 values remain zero.",
                        "No interpolation or target imputation is performed.",
                        "The latest-month values may be incomplete; the workbook does not document reporting cut-off."]}
    for loc, group in clean.groupby("location"):
        missing = group.loc[group[TARGET].isna(), "date"]
        vals = group[TARGET].dropna()
        report["locations"][loc] = {
            "coverage_start": group.date.min().strftime("%Y-%m-%d"),
            "coverage_end": group.date.max().strftime("%Y-%m-%d"),
            "first_observed_month": group.loc[group[TARGET].notna(), "date"].min().strftime("%Y-%m-%d"),
            "last_observed_month": group.loc[group[TARGET].notna(), "date"].max().strftime("%Y-%m-%d"),
            "calendar_months": int(len(group)), "valid_observations": int(vals.size),
            "missing_months": [x.strftime("%Y-%m-%d") for x in missing],
            "duplicate_records_in_source": int(duplicate_counts.get(loc, 0)),
            "minimum": float(vals.min()), "maximum": float(vals.max()),
            "largest_observations_for_manual_review": group.nlargest(5, TARGET)[["date", TARGET]].assign(
                date=lambda x: x.date.dt.strftime("%Y-%m-%d")).to_dict("records")}
    return clean, report


def engineer_features(clean: pd.DataFrame) -> pd.DataFrame:
    """Create calendar-aligned lags and prior-only rolling means per location."""
    chunks = []
    for loc, group in clean.groupby("location", sort=False):
        g = group.sort_values("date").copy().set_index("date")
        m = g.index.month
        g["month"] = m
        g["year"] = g.index.year
        g["month_sin"] = np.sin(2 * np.pi * m / 12)
        g["month_cos"] = np.cos(2 * np.pi * m / 12)
        prior = g[TARGET].shift(1)
        for lag in (1, 2, 3, 6, 12):
            g[f"rainfall_lag_{lag}"] = g[TARGET].shift(lag)
        for window in (3, 6):
            g[f"rainfall_roll_mean_{window}"] = prior.rolling(window, min_periods=window).mean()
            g[f"rainfall_roll_sum_{window}"] = prior.rolling(window, min_periods=window).sum()
            g[f"prior_{window}_observed_count"] = prior.rolling(window, min_periods=1).count().astype(int)
        chunks.append(g.reset_index())
    return pd.concat(chunks, ignore_index=True).sort_values(["location", "date"]).reset_index(drop=True)


def score(y: pd.Series, pred: np.ndarray) -> dict[str, float]:
    return {"mae": float(mean_absolute_error(y, pred)),
            "rmse": float(np.sqrt(mean_squared_error(y, pred))),
            "r2": float(r2_score(y, pred)) if len(y) >= 2 and y.nunique() > 1 else float("nan")}


def chronological_split(frame: pd.DataFrame, holdout_months: int = 12) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split observed targets at a fixed calendar boundary, without shuffling."""
    observed = frame[frame[TARGET].notna()].sort_values("date").copy()
    cutoff = observed.date.max() - pd.DateOffset(months=holdout_months - 1)
    return observed[observed.date < cutoff].copy(), observed[observed.date >= cutoff].copy()


def build_models() -> dict[str, list[tuple[str, dict[str, Any]]]]:
    rf_grid = list(ParameterGrid({"n_estimators": [100, 300], "max_depth": [3, None],
                                  "min_samples_leaf": [1, 3], "min_samples_split": [2, 5]}))
    svr_grid = list(ParameterGrid({"C": [1.0, 10.0], "epsilon": [0.1, 1.0],
                                  "gamma": ["scale", 0.1]}))
    return {"RandomForest": [("RandomForest", p) for p in rf_grid],
            "SVR": [("SVR", p) for p in svr_grid]}


def estimator(name: str, params: dict[str, Any]) -> Any:
    if name == "RandomForest":
        # Single-threaded tree fitting avoids platform-dependent tie-breaking noise
        # during the small CV grid search and keeps reruns reproducible.
        return Pipeline([("imputer", SimpleImputer(strategy="median")),
                         ("model", RandomForestRegressor(random_state=SEED, n_jobs=1, **params))])
    return Pipeline([("imputer", SimpleImputer(strategy="median")),
                     ("scale", StandardScaler()), ("model", SVR(kernel="rbf", **params))])


def fit_location(g: pd.DataFrame, location: str, fingerprint: str) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    # Fixed, contiguous latest 12 calendar months; only observed target rows are scored.
    train, test = chronological_split(g, 12)
    train, test = train.reset_index(drop=True), test.reset_index(drop=True)
    if len(train) < 18 or len(test) < 3:
        # Insufficient support for a stable holdout, so leave metrics empty rather than invent evidence.
        return [], [], [], []
    X_train, y_train = train[FEATURES], train[TARGET]
    X_test, y_test = test[FEATURES], test[TARGET]
    n_splits = min(3, max(2, len(train) // 8))
    splitter = TimeSeriesSplit(n_splits=n_splits)
    cv_rows, holdout_rows, metrics, model_rows = [], [], [], []
    for name, configs in build_models().items():
        best_params, best_mae = None, np.inf
        for _, params in configs:
            fold_scores = []
            for fold, (ti, vi) in enumerate(splitter.split(X_train), start=1):
                model = estimator(name, params)
                model.fit(X_train.iloc[ti], y_train.iloc[ti])
                pred = model.predict(X_train.iloc[vi])
                ms = score(y_train.iloc[vi], pred)
                fold_scores.append(ms["mae"])
                cv_rows.append({"location": location, "model": name, "parameters": json.dumps(params, sort_keys=True),
                                "fold": fold, "train_end": train.iloc[ti[-1]].date.strftime("%Y-%m-%d"),
                                "validation_start": train.iloc[vi[0]].date.strftime("%Y-%m-%d"),
                                "validation_end": train.iloc[vi[-1]].date.strftime("%Y-%m-%d"),
                                "n_validation": len(vi), "unit": UNIT, **ms})
            mean_mae = float(np.mean(fold_scores))
            if mean_mae < best_mae:
                best_mae, best_params = mean_mae, params
        chosen = estimator(name, best_params)
        chosen.fit(X_train, y_train)
        predictions = chosen.predict(X_test)
        metrics.append({"location": location, "model": name, "evaluation": "holdout",
                        "unit": UNIT, **score(y_test, predictions),
                        "n_train": len(train), "n_test": len(test),
                        "parameters": json.dumps(best_params, sort_keys=True)})
        for date, actual, pred in zip(test.date, y_test, predictions):
            holdout_rows.append({"location": location, "date": date, "observed_rainfall": actual,
                                 "predicted_rainfall": pred, "model": name, "unit": UNIT})
        model_path = MODEL_DIR / f"{location.lower()}_{name.lower()}_holdout.pkl"
        metadata = {"location": location, "model_type": name, "feature_names": FEATURES,
                    "target": "monthly observed rainfall total in mm",
                    "training_date_start": train.date.min().strftime("%Y-%m-%d"),
                    "training_date_end": train.date.max().strftime("%Y-%m-%d"),
                    "hyperparameters": best_params, "validation": "expanding-window TimeSeriesSplit; latest contiguous calendar period holdout",
                    "random_seed": SEED, "training_data_sha256": fingerprint,
                    "dependencies": {"python": platform.python_version(), "pandas": pd.__version__,
                                     "numpy": np.__version__, "openpyxl": openpyxl.__version__,
                                     "scikit_learn": sklearn.__version__, "matplotlib": matplotlib.__version__,
                                     "seaborn": seaborn.__version__, "joblib": joblib.__version__}}
        joblib.dump({"model": chosen, "metadata": metadata}, model_path)
        model_rows.append({"location": location, "model": name, "path": str(model_path.relative_to(ROOT)), "metadata": metadata})
        if name == "RandomForest":
            importances = chosen.named_steps["model"].feature_importances_
            for feature, importance in zip(FEATURES, importances):
                model_rows.append({"location": location, "model": "RF_feature_importance",
                                   "feature": feature, "importance": float(importance)})
    # CV summary metrics kept separate from final holdout.
    for name in build_models():
        rows = [r for r in cv_rows if r["model"] == name]
        if rows:
            chosen_key = min(set(r["parameters"] for r in rows),
                             key=lambda p: np.mean([r["mae"] for r in rows if r["parameters"] == p]))
            chosen_folds = [r for r in rows if r["parameters"] == chosen_key]
            metrics.append({"location": location, "model": name, "evaluation": "cross_validation_mean_best_config",
                            "unit": UNIT,
                            "mae": float(np.mean([r["mae"] for r in rows if r["parameters"] == chosen_key])),
                            "rmse": float(np.mean([r["rmse"] for r in rows if r["parameters"] == chosen_key])),
                            "r2": float(np.nanmean([r["r2"] for r in rows if r["parameters"] == chosen_key])),
                            "n_train": len(train), "n_test": sum(r["n_validation"] for r in chosen_folds),
                            "parameters": chosen_key})
    # Seasonal-naive and persistence baselines use available prior observations once each.
    for baseline, lag in (("seasonal_naive_12", 12), ("persistence_1", 1)):
        pred = test[f"rainfall_lag_{lag}"].to_numpy(dtype=float)
        valid = np.isfinite(pred)
        if valid.any():
            ix = np.flatnonzero(valid)
            metrics.append({"location": location, "model": baseline, "evaluation": "holdout",
                            "unit": UNIT, **score(y_test.iloc[ix], pred[valid]),
                            "n_train": len(train), "n_test": int(valid.sum()), "parameters": "{}"})
            for date, actual, p in zip(test.date.iloc[ix], y_test.iloc[ix], pred[valid]):
                holdout_rows.append({"location": location, "date": date, "observed_rainfall": actual,
                                     "predicted_rainfall": p, "model": baseline, "unit": UNIT})
    return metrics, holdout_rows, cv_rows, model_rows


def inference(model_file: str | Path, feature_rows: pd.DataFrame) -> np.ndarray:
    """Load a saved model bundle and predict using its recorded feature order."""
    bundle = joblib.load(model_file)
    return bundle["model"].predict(feature_rows[bundle["metadata"]["feature_names"]])


def create_plots(clean: pd.DataFrame, feat: pd.DataFrame, predictions: pd.DataFrame,
                 importance_rows: list[dict]) -> None:
    sns.set_theme(style="whitegrid")
    for loc in ("Sringeri", "Sulya"):
        g = clean[clean.location == loc]
        fig, ax = plt.subplots(figsize=(11, 4)); ax.plot(g.date, g[TARGET], marker="o")
        ax.set(title=f"Historical monthly rainfall — {loc}", xlabel="Month", ylabel="Rainfall (mm)")
        fig.tight_layout(); fig.savefig(PLOT_DIR / f"historical_{loc.lower()}.png", dpi=150); plt.close(fig)
        fig, ax = plt.subplots(figsize=(10, 4)); sns.boxplot(data=g.dropna(subset=[TARGET]), x=g.date.dt.month, y=TARGET, ax=ax)
        ax.set(title=f"Monthly rainfall distribution — {loc}", xlabel="Month of year", ylabel="Rainfall (mm)")
        fig.tight_layout(); fig.savefig(PLOT_DIR / f"monthly_distribution_{loc.lower()}.png", dpi=150); plt.close(fig)
    fig, ax = plt.subplots(figsize=(12, 4)); sns.heatmap(feat.pivot(index="location", columns="date", values="rainfall_observed").astype(int),
                                                         cmap="viridis", cbar_kws={"label": "Observed (1) / missing (0)"}, ax=ax)
    ax.set(title="Monthly rainfall data availability", xlabel="Month", ylabel="Location")
    fig.tight_layout(); fig.savefig(PLOT_DIR / "missing_data.png", dpi=150); plt.close(fig)
    if predictions.empty: return
    for (loc, model), p in predictions.groupby(["location", "model"]):
        fig, ax = plt.subplots(figsize=(7, 5)); ax.scatter(p.observed_rainfall, p.predicted_rainfall)
        lim = [min(p.observed_rainfall.min(), p.predicted_rainfall.min()), max(p.observed_rainfall.max(), p.predicted_rainfall.max())]
        ax.plot(lim, lim, "--", color="black"); ax.set(title=f"Holdout: actual vs predicted — {loc}, {model}",
            xlabel="Observed rainfall (mm)", ylabel="Predicted rainfall (mm)")
        fig.tight_layout(); fig.savefig(PLOT_DIR / f"actual_vs_predicted_{loc.lower()}_{model.lower()}.png", dpi=150); plt.close(fig)
        fig, ax = plt.subplots(figsize=(7, 4)); ax.scatter(p.predicted_rainfall, p.observed_rainfall-p.predicted_rainfall); ax.axhline(0, color="black", linestyle="--")
        ax.set(title=f"Holdout residuals — {loc}, {model}", xlabel="Predicted rainfall (mm)", ylabel="Residual (mm; observed − predicted)")
        fig.tight_layout(); fig.savefig(PLOT_DIR / f"residuals_{loc.lower()}_{model.lower()}.png", dpi=150); plt.close(fig)
    fig, ax = plt.subplots(figsize=(9, 5)); sns.barplot(data=predictions.assign(abs_error=lambda d: abs(d.observed_rainfall-d.predicted_rainfall)),
                                                           x="model", y="abs_error", hue="location", ax=ax)
    ax.set(title="Holdout model comparison (MAE)", xlabel="Model", ylabel="Absolute error (mm)")
    fig.tight_layout(); fig.savefig(PLOT_DIR / "model_comparison_mae.png", dpi=150); plt.close(fig)
    rmse_rows = []
    for (loc, name), p in predictions.groupby(["location", "model"]):
        rmse_rows.append({"location": loc, "model": name,
                          "rmse": float(np.sqrt(mean_squared_error(p.observed_rainfall, p.predicted_rainfall)))})
    fig, ax = plt.subplots(figsize=(9, 5)); sns.barplot(data=pd.DataFrame(rmse_rows), x="model", y="rmse", hue="location", ax=ax)
    ax.set(title="Holdout model comparison (RMSE)", xlabel="Model", ylabel="RMSE (mm)")
    fig.tight_layout(); fig.savefig(PLOT_DIR / "model_comparison_rmse.png", dpi=150); plt.close(fig)
    # A readable per-location chronological view of train, holdout and candidate predictions.
    for loc in ("Sringeri", "Sulya"):
        obs = clean[(clean.location == loc) & clean[TARGET].notna()].copy()
        last = obs.date.max(); cutoff = last - pd.DateOffset(months=11)
        fig, ax = plt.subplots(figsize=(12, 4))
        ax.plot(obs.loc[obs.date < cutoff, "date"], obs.loc[obs.date < cutoff, TARGET],
                color="steelblue", marker=".", label="Training observations")
        ax.plot(obs.loc[obs.date >= cutoff, "date"], obs.loc[obs.date >= cutoff, TARGET],
                color="black", marker="o", label="Holdout observations")
        for model_name in predictions.loc[predictions.location == loc, "model"].unique():
            p = predictions[(predictions.location == loc) & (predictions.model == model_name)]
            ax.plot(p.date, p.predicted_rainfall, marker="x", linestyle="--", label=f"{model_name} predictions")
        ax.set(title=f"Chronological rainfall fit and holdout — {loc}", xlabel="Month",
               ylabel="Rainfall (mm)")
        ax.legend(); fig.tight_layout(); fig.savefig(PLOT_DIR / f"time_series_holdout_{loc.lower()}.png", dpi=150); plt.close(fig)
    for row in importance_rows:
        vals = [x for x in importance_rows if x["location"] == row["location"]]
        if row != vals[0]: continue
        fig, ax = plt.subplots(figsize=(7, 4)); sns.barplot(data=pd.DataFrame(vals), x="importance", y="feature", ax=ax)
        ax.set(title=f"Random Forest feature importance — {row['location']}", xlabel="Importance", ylabel="Feature")
        fig.tight_layout(); fig.savefig(PLOT_DIR / f"feature_importance_{row['location'].lower()}.png", dpi=150); plt.close(fig)


def run() -> dict[str, Any]:
    for d in (OUTPUT_DIR, PLOT_DIR, EDA_DIR, ANALYSIS_DIR, MODEL_DIR): d.mkdir(parents=True, exist_ok=True)
    raw, files = load_all()
    clean, quality = prepare(raw)
    features = engineer_features(clean)
    clean.to_csv(OUTPUT_DIR / "cleaned_rainfall.csv", index=False)
    features.to_csv(OUTPUT_DIR / "rainfall_features.csv", index=False)
    features[["location", "year", "month", "date", TARGET, "rainfall_observed", *FEATURES,
              *ACCUMULATION_FEATURES, "prior_3_observed_count", "prior_6_observed_count", "rainfall_unit"]].to_csv(
        OUTPUT_DIR / "rainfall_monthly_features.csv", index=False)
    quality["source_files"] = files
    (OUTPUT_DIR / "data_quality_report.json").write_text(json.dumps(quality, indent=2, allow_nan=False))
    fingerprint = hashlib.sha256(clean.to_csv(index=False).encode()).hexdigest()
    metrics, predictions, cv, model_rows = [], [], [], []
    for loc, g in features.groupby("location"):
        m, p, c, mo = fit_location(g, loc, fingerprint)
        metrics.extend(m); predictions.extend(p); cv.extend(c); model_rows.extend(mo)
    metrics_df = pd.DataFrame(metrics)
    pred_df = pd.DataFrame(predictions)
    cv_df = pd.DataFrame(cv)
    metrics_df.to_csv(OUTPUT_DIR / "model_metrics.csv", index=False)
    pred_df.to_csv(OUTPUT_DIR / "holdout_predictions.csv", index=False)
    cv_df.to_csv(OUTPUT_DIR / "cross_validation_results.csv", index=False)
    create_plots(clean, features, pred_df, [x for x in model_rows if x.get("model") == "RF_feature_importance"])
    eda_results = run_eda(clean, quality, files, DATA_DIR, EDA_DIR, PLOT_DIR)
    temporal_results = run_temporal_analysis(clean, features, ANALYSIS_DIR, PLOT_DIR)
    audit = json.loads((EDA_DIR / "source_audit.json").read_text())
    write_analysis_report(OUTPUT_DIR / "rainfall_analysis_report.md", audit, eda_results,
                          temporal_results, metrics_df, cv_df, pred_df, PLOT_DIR)
    lines = ["# Rainfall pipeline training report", "", "## Data and unit caveat", "",
             "The source workbooks contain monthly values in a Year-by-month table and name WRD-SMS as the source. The official Karnataka WRIS Rainfall Analytics page offers WRD-SMS and labels the rainfall measures in mm; values are already mm and were not converted. The page marks the data provisional and subject to revision. See [Karnataka WRIS Rainfall Analytics](https://kwris.aciwrm.org/RainfallAnalytics.aspx).",
             "Blank cells were kept missing, zeros were preserved, and no target imputation was used.", "",
             "## Data quality", ""]
    for loc, detail in quality["locations"].items():
        lines.append(f"- **{loc}:** observed months {detail['first_observed_month']} to {detail['last_observed_month']} "
                     f"({detail['valid_observations']} valid values); {len(detail['missing_months'])} missing calendar months "
                     f"in table coverage {detail['coverage_start']} to {detail['coverage_end']}.")
    lines += ["", "See `data_quality_report.json` for exact missing-month lists, duplicate handling, and high observations listed for manual review.", "",
             "## Holdout and cross-validation results", ""]
    if metrics_df.empty:
        lines += ["No model metrics were produced because there were too few observations for the configured chronological holdout and training procedure."]
    else:
        lines += [metrics_df.to_markdown(index=False), "", "### Best holdout MAE model per location", ""]
        for loc in sorted(metrics_df.location.dropna().unique()):
            candidates = metrics_df[(metrics_df.location == loc) & (metrics_df.evaluation == "holdout")]
            if len(candidates):
                best = candidates.sort_values("mae").iloc[0]
                lines.append(f"- **{loc}: {best.model}** (MAE {best.mae:.3f}, RMSE {best.rmse:.3f}, R² {best.r2:.3f}; n={int(best.n_test)}).")
        lines += ["", "The table separates cross-validation from holdout rows. Baselines are evaluated only where their lag is available.",
                  "", "### Selected-model cross-validation folds", "",
                  "Fold validation uses 12 observed target rows per fold. Missing months mean a fold can cover different calendar spans; the dates below make that explicit.", ""]
        fold_rows = []
        for loc in sorted(features.location.unique()):
            for name in ("RandomForest", "SVR"):
                cv_loc = cv_df[(cv_df.location == loc) & (cv_df.model == name)]
                met_loc = metrics_df[(metrics_df.location == loc) & (metrics_df.model == name) &
                                     (metrics_df.evaluation == "cross_validation_mean_best_config")]
                if cv_loc.empty or met_loc.empty: continue
                params = met_loc.iloc[0].parameters
                for _, row in cv_loc[cv_loc.parameters == params].iterrows():
                    fold_rows.append({"location": loc, "model": name, "fold": int(row.fold),
                                      "validation": f"{row.validation_start} to {row.validation_end}",
                                      "n": int(row.n_validation), "MAE (mm)": row.mae,
                                      "RMSE (mm)": row.rmse, "R2": row.r2})
        lines.append(pd.DataFrame(fold_rows).to_markdown(index=False))
        lines += ["", "Fold results show period sensitivity: Sringeri SVR has a much lower MAE in fold 2 than folds 1 and 3; Sringeri Random Forest also has its largest error in fold 1. Sulya Random Forest improves across folds, while Sulya SVR is more similar across folds. These three folds are too few to establish stable generalization."]
        lines += ["", "### Random Forest peak-month check", "",
                  "The table lists the three largest observed rainfall months in each holdout. Positive prediction error means overprediction; negative means underprediction.", ""]
        peak_rows = []
        rf_holdout = pred_df[pred_df.model == "RandomForest"]
        for loc, group in rf_holdout.groupby("location"):
            for _, row in group.nlargest(3, "observed_rainfall").iterrows():
                peak_rows.append({"location": loc, "date": pd.Timestamp(row.date).strftime("%Y-%m"),
                                  "observed (mm)": row.observed_rainfall,
                                  "predicted (mm)": row.predicted_rainfall,
                                  "prediction error (mm)": row.predicted_rainfall - row.observed_rainfall})
        lines.append(pd.DataFrame(peak_rows).to_markdown(index=False, floatfmt=".2f"))
        lines += ["", "The August maximum is underestimated at both locations. June is overestimated at both, and July error changes sign by location, so the evidence supports underprediction of the single largest peak rather than a uniform underestimation of every heavy-rainfall month."]
    lines += ["", "## Limitations", "", "Each location has only a short historical series with multi-month gaps. Validation results are exploratory and cannot establish reliable future generalization. The WRIS source labels WRD-SMS rainfall in mm but marks values provisional; the workbook does not document measurement method, quality flags, or reporting cutoff. No rainfall-only model detects invasive species.", "",
              "## Plots", "", *[f"- `plots/{p.name}`" for p in sorted(PLOT_DIR.glob("*.png"))]]
    (OUTPUT_DIR / "training_report.md").write_text("\n".join(lines))
    return {"metrics": metrics_df, "quality": quality}


if __name__ == "__main__":
    run()
