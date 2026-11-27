"""Train and evaluate an offline, one-observation-ahead SJC forecast."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, mean_squared_error, r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

from backend.jobs.import_igold_history import LAST_CONFIRMED_DAY, WORKSPACE_SNAPSHOT
from ml.src.prepare import (
    DATASET_ID, FEATURE_COLUMNS, LINEAR_FEATURE_COLUMNS, RAW_SHA256, ROOT,
    assign_splits, before_origin, make_samples, source_history,
)

matplotlib.use("Agg")
from matplotlib import pyplot as plt

RUN_ID = "sjc-v1-20261125"
MODEL_NAMES = ("naive", "linear", "xgboost_v1")
DISPLAY_NAMES = {"naive": "Naive", "linear": "Hồi quy tuyến tính", "xgboost_v1": "XGBoost V1"}
TIE_TOLERANCE_VND = 1
XGB_CANDIDATES = (
    {"max_depth": 2, "n_estimators": 160, "learning_rate": 0.05},
    {"max_depth": 2, "n_estimators": 320, "learning_rate": 0.05},
    {"max_depth": 3, "n_estimators": 200, "learning_rate": 0.05},
)
XGB_COMMON = dict(
    objective="reg:squarederror", tree_method="hist", reg_lambda=1.0,
    subsample=1.0, colsample_bytree=1.0, random_state=42, n_jobs=1,
)


def make_linear():
    return make_pipeline(StandardScaler(), LinearRegression())


def make_xgb(params: dict):
    return XGBRegressor(**XGB_COMMON, **params)


def walk_forward(labeled: pd.DataFrame, validation: pd.DataFrame, columns: tuple, factory) -> np.ndarray:
    predictions = []
    for indices in np.array_split(np.arange(len(validation)), 3):
        fold = validation.iloc[indices]
        fit = before_origin(labeled, fold["observation_date"].iloc[0])
        estimator = factory()
        estimator.fit(fit[list(columns)], fit["target_buy"])
        predictions.append(estimator.predict(fold[list(columns)]))
    return np.concatenate(predictions)


def direction(values: np.ndarray | pd.Series) -> np.ndarray:
    return np.select([values > TIE_TOLERANCE_VND, values < -TIE_TOLERANCE_VND], [1, -1], default=0)


def score(samples: pd.DataFrame, predictions: np.ndarray) -> dict:
    actual = samples["target_buy"].to_numpy(dtype=float)
    origin_price = samples["buy"].to_numpy(dtype=float)
    predictions = np.asarray(predictions, dtype=float)
    if predictions.shape != actual.shape or not np.isfinite(predictions).all() or (predictions <= 0).any():
        raise ValueError("Predictions must be finite, positive and aligned to the targets")
    mae = float(mean_absolute_error(actual, predictions))
    mse = float(mean_squared_error(actual, predictions))
    return {
        "mae": mae,
        "mse": mse,
        "rmse": mse ** 0.5,
        "mape_percent": float(mean_absolute_percentage_error(actual, predictions)) * 100,
        "r2": float(r2_score(actual, predictions)),
        "directional_accuracy_percent": float(
            np.mean(direction(actual - origin_price) == direction(predictions - origin_price))
        ) * 100,
    }


def date_span(rows: pd.DataFrame) -> dict:
    return {
        "n": len(rows),
        "first_origin": rows["observation_date"].iloc[0].date().isoformat(),
        "last_origin": rows["observation_date"].iloc[-1].date().isoformat(),
        "first_target": rows["target_date"].iloc[0].date().isoformat(),
        "last_target": rows["target_date"].iloc[-1].date().isoformat(),
    }


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def plot_test(test: pd.DataFrame, predictions: dict, metrics: dict, path: Path) -> None:
    figure, (prices, errors) = plt.subplots(
        2, 1, figsize=(10, 6), height_ratios=(2, 1), layout="constrained",
    )
    time = test["target_date"]
    actual = test["target_buy"].to_numpy()
    colors = {"naive": "#607186", "linear": "#277c70", "xgboost_v1": "#ad681a"}
    prices.plot(time, actual / 1e6, color="#152035", lw=2, label="Giá thực tế")
    for name, values in predictions.items():
        prices.plot(time, values / 1e6, color=colors[name], lw=1.1, alpha=0.8, label=DISPLAY_NAMES[name])
    prices.set(title="Giá SJC mua vào trên tập kiểm thử", ylabel="Triệu đồng/lượng")
    prices.legend(ncols=2, loc="best")
    prices.grid(alpha=0.2)
    errors.barh(
        [DISPLAY_NAMES[name] for name in MODEL_NAMES],
        [metrics[name]["mae"] / 1e6 for name in MODEL_NAMES],
        color=[colors[name] for name in MODEL_NAMES],
    )
    errors.bar_label(errors.containers[0], fmt="%.3f", padding=4)
    errors.margins(x=0.18)
    errors.invert_yaxis()
    errors.set(xlabel="MAE (triệu đồng/lượng)", title="Sai số tuyệt đối trung bình")
    figure.savefig(path, dpi=180)
    plt.close(figure)


def run(run_id: str, *, output_root: Path = ROOT) -> None:
    data_dir = output_root / "data/processed" / DATASET_ID
    model_dir = output_root / "ml/artifacts" / run_id
    report_dir = output_root / "ml/results" / run_id
    if any(path.exists() for path in (model_dir, report_dir)):
        raise FileExistsError("Run ID has published outputs. Use a new --run-id.")

    samples = assign_splits(make_samples(source_history()))
    development = samples.loc[samples["split"].isin(["train", "validation", "boundary_purged"])]
    train, validation, test = (samples.loc[samples["split"].eq(split)] for split in ("train", "validation", "test"))
    if not (train["target_date"].max() < validation["observation_date"].min()
            and validation["target_date"].max() < test["observation_date"].min()):
        raise ValueError("A target crosses a split boundary")

    validation_scores = {
        "naive": score(validation, validation["buy"].to_numpy()),
        "linear": score(validation, walk_forward(development, validation, LINEAR_FEATURE_COLUMNS, make_linear)),
    }
    trials = []
    for params in XGB_CANDIDATES:
        values = walk_forward(development, validation, FEATURE_COLUMNS, lambda: make_xgb(params))
        trials.append({"parameters": params, "metrics": score(validation, values)})
    best_xgb = min(trials, key=lambda trial: trial["metrics"]["mae"])
    validation_scores["xgboost_v1"] = best_xgb["metrics"]
    selected = min(MODEL_NAMES, key=lambda name: validation_scores[name]["mae"])

    # Refit only after choosing the candidate on validation. Model weights remain fixed on test.
    refit = before_origin(development, test["observation_date"].min())
    linear = make_linear().fit(refit[list(LINEAR_FEATURE_COLUMNS)], refit["target_buy"])
    xgb = make_xgb(best_xgb["parameters"]).fit(refit[list(FEATURE_COLUMNS)], refit["target_buy"])
    x_test_linear = test[list(LINEAR_FEATURE_COLUMNS)]
    x_test_xgb = test[list(FEATURE_COLUMNS)]
    predictions = {
        "naive": test["buy"].to_numpy(),
        "linear": linear.predict(x_test_linear),
        "xgboost_v1": xgb.predict(x_test_xgb),
    }
    test_scores = {name: score(test, values) for name, values in predictions.items()}

    dataset = samples.to_csv(index=False, date_format="%Y-%m-%d", float_format="%.17g", lineterminator="\n").encode()
    dataset_path = data_dir / "samples.csv"
    data_dir.mkdir(parents=True, exist_ok=True)
    if dataset_path.exists() and dataset_path.read_bytes() != dataset:
        raise ValueError("Existing dataset content differs. Bump DATASET_ID when changing its contract.")
    for parent in (model_dir.parent, report_dir.parent):
        parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(dir=model_dir.parent) as model_tmp, TemporaryDirectory(dir=report_dir.parent) as report_tmp:
        model_stage, report_stage = Path(model_tmp) / "bundle", Path(report_tmp) / "bundle"
        model_stage.mkdir()
        report_stage.mkdir()
        xgb_path = model_stage / "xgboost_v1.ubj"
        xgb.save_model(xgb_path)
        xgb_roundtrip = XGBRegressor()
        xgb_roundtrip.load_model(xgb_path)
        np.testing.assert_array_equal(predictions["xgboost_v1"], xgb_roundtrip.predict(x_test_xgb))

        scaler, regression = linear.steps[0][1], linear.steps[1][1]
        linear_path = model_stage / "linear.json"
        write_json(linear_path, {
            "features": LINEAR_FEATURE_COLUMNS,
            "mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
            "coefficients": regression.coef_.tolist(), "intercept": float(regression.intercept_),
        })
        saved = json.loads(linear_path.read_text(encoding="utf-8"))
        linear_roundtrip = (
            (test[saved["features"]].to_numpy() - saved["mean"]) / saved["scale"]
        ) @ np.asarray(saved["coefficients"]) + saved["intercept"]
        np.testing.assert_allclose(predictions["linear"], linear_roundtrip, rtol=1e-12)

        actual = test[["observation_date", "target_date", "buy", "target_buy"]].copy()
        actual["actual_direction"] = direction(actual["target_buy"] - actual["buy"])
        for name, values in predictions.items():
            actual[f"{name}_prediction"] = values
            actual[f"{name}_direction"] = direction(values - actual["buy"])
        actual.to_csv(report_stage / "backtest_predictions.csv", index=False, date_format="%Y-%m-%d",
                      float_format="%.17g")
        plot_test(test, predictions, test_scores, report_stage / "backtest.png")

        manifest = {
            "run_id": run_id,
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "dataset_id": DATASET_ID,
            "dataset_path": dataset_path.relative_to(output_root).as_posix(),
            "dataset_sha256": hashlib.sha256(dataset).hexdigest(),
            "raw_source": "iGold daily close, SJC 1L/10L/1KG, HCM",
            "raw_path": WORKSPACE_SNAPSHOT.relative_to(ROOT).as_posix(),
            "raw_sha256": RAW_SHA256,
            "source_url": "https://igoldvn.com/lich-su-gia-vang",
            "cutoff_date": LAST_CONFIRMED_DAY.isoformat(),
            "source_timing": "Retrospective daily close in Asia/Ho_Chi_Minh; publication time not recorded",
            "target": "dealer buy price at next eligible daily observation",
            "unit": "VND/luong",
            "features": {"naive": ["buy"], "linear": LINEAR_FEATURE_COLUMNS, "xgboost_v1": FEATURE_COLUMNS},
            "feature_clock": "observation periods; trailing rolling windows include the current close; volatility uses sample std",
            "externals_used": [],
            "direction_tie_tolerance_vnd": TIE_TOLERANCE_VND,
            "selected_by_validation_mae": selected,
            "xgboost_parameters": {**XGB_COMMON, **best_xgb["parameters"]},
            "split": {name: date_span(rows) for name, rows in (
                ("train", train), ("validation", validation), ("test", test), ("final_refit", refit),
            )},
            "row_counts": samples["split"].value_counts().to_dict(),
            "versions": {name: version(name) for name in ("numpy", "pandas", "scikit-learn", "xgboost", "matplotlib")},
        }
        write_json(model_stage / "metadata.json", manifest)
        write_json(report_stage / "metrics.json", {
            "dataset_id": DATASET_ID, "run_id": run_id, "test_sample_count": len(test),
            "test_first_target": manifest["split"]["test"]["first_target"],
            "test_last_target": manifest["split"]["test"]["last_target"],
            "selected_by_validation_mae": selected,
            "validation": validation_scores, "xgboost_validation_trials": trials, "test": test_scores,
        })
        if not dataset_path.exists():
            dataset_path.write_bytes(dataset)
        model_stage.rename(model_dir)
        report_stage.rename(report_dir)

    print(f"{DATASET_ID}: {len(samples)} observations. Test: {len(test)} samples.")
    print(f"Selected before test: {selected}")
    for name in MODEL_NAMES:
        print(f"{name}: validation MAE {validation_scores[name]['mae']:,.2f}; test MAE {test_scores[name]['mae']:,.2f} VND/luong")
    print(f"Reports: {report_dir.relative_to(output_root)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default=RUN_ID)
    args = parser.parse_args()
    if not args.run_id or not args.run_id.isascii() or not args.run_id.replace("-", "").replace("_", "").isalnum():
        parser.error("--run-id accepts ASCII letters, numbers, hyphens and underscores")
    run(args.run_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
