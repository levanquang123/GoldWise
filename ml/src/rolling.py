"""One bounded experiment for the 09:30 SJC forecast."""

import base64
import json
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from ml.src.prepare import FEATURE_COLUMNS, LINEAR_FEATURE_COLUMNS, ROOT, make_samples, source_history

VERSION = "sjc-rolling-v1.1"
BUNDLE = ROOT / "ml/artifacts" / VERSION / "rolling-models.json"
HORIZONS = (1, 2, 3)
MODELS = ("naive", "linear", "xgboost_v1")
VALIDATION_START = pd.Timestamp("2026-05-09")
TEST_START = pd.Timestamp("2026-08-17")
XGB_PARAMS = {"max_depth": 3, "n_estimators": 200, "learning_rate": 0.05}


def feature_rows(history):
    return make_samples(history)


def labeled_rows(history):
    rows = feature_rows(history)
    for days in HORIZONS:
        target = rows.observation_date.shift(-days)
        aligned = target.eq(rows.observation_date + pd.Timedelta(days=days))
        rows[f"buy_{days}"] = rows.buy.shift(-days).where(aligned)
        rows[f"sell_{days}"] = rows.sell.shift(-days).where(aligned)
    rows["last_target"] = rows.observation_date + pd.Timedelta(days=max(HORIZONS))
    return rows.dropna(subset=[*FEATURE_COLUMNS, *[f"{s}_{h}" for h in HORIZONS for s in ("buy", "sell")]])


def fit(rows):
    from ml.src.train import make_linear, make_xgb

    models = {name: {} for name in MODELS[1:]}
    for days in HORIZONS:
        buy = rows[f"buy_{days}"]
        for part, label in (("buy", buy), ("spread", rows[f"sell_{days}"] - buy)):
            key = f"{part}_{days}"
            linear = make_linear().fit(rows[list(LINEAR_FEATURE_COLUMNS)], label)
            scaler, estimator = (step for _, step in linear.steps)
            models["linear"][key] = dict(mean=scaler.mean_.tolist(), scale=scaler.scale_.tolist(),
                                          coef=estimator.coef_.tolist(), intercept=float(estimator.intercept_))
            xgb = make_xgb(XGB_PARAMS).fit(rows[list(FEATURE_COLUMNS)], label)
            models["xgboost_v1"][key] = base64.b64encode(xgb.get_booster().save_raw(raw_format="ubj")).decode("ascii")
    return models


def predict(rows, models):
    result = {"naive": {days: (rows.buy.to_numpy(), rows.sell.to_numpy()) for days in HORIZONS}}
    for model, artifacts in models.items():
        data = rows[list(LINEAR_FEATURE_COLUMNS if model == "linear" else FEATURE_COLUMNS)]
        values = {}
        for key, artifact in artifacts.items():
            if model == "linear":
                values[key] = (data.to_numpy() - artifact["mean"]) / artifact["scale"] @ np.asarray(artifact["coef"]) + artifact["intercept"]
            else:
                estimator = XGBRegressor(n_jobs=1)
                estimator.load_model(bytearray(base64.b64decode(artifact, validate=True)))
                values[key] = estimator.predict(data)
        result[model] = {}
        for days in HORIZONS:
            buy = values[f"buy_{days}"].astype(float)
            result[model][days] = (buy, buy + np.maximum(0, values[f"spread_{days}"]))
    return result


def errors(rows, forecasts):
    return {name: {(side, days): np.abs(rows[f"{side}_{days}"].to_numpy() - predicted)
                   for days, pair in periods.items() for side, predicted in zip(("buy", "sell"), pair)}
            for name, periods in forecasts.items()}


def summarize(scores):
    return {name: [{"side": side, "horizon": days, "samples": len(errors), "mae": float(errors.mean())}
                   for (side, days), errors in groups.items()] for name, groups in scores.items()}


def experiment(path: Path = BUNDLE):
    from ml.src.prepare import DATASET_ID, RAW_SHA256

    rows = labeled_rows(source_history())
    validation = rows[(rows.observation_date >= VALIDATION_START) & (rows.last_target < TEST_START)]
    test = rows[rows.observation_date >= TEST_START]
    folds = []
    for indices in np.array_split(np.arange(len(validation)), 3):
        fold = validation.iloc[indices]
        eligible = rows[rows.last_target < fold.observation_date.iloc[0]]
        folds.append(errors(fold, predict(fold, fit(eligible))))
    scores = summarize({name: {group: np.concatenate([fold[name][group] for fold in folds])
                              for group in folds[0][name]} for name in MODELS})
    aggregate = {name: float(np.mean([cell["mae"] for cell in cells])) for name, cells in scores.items()}
    selected = min(MODELS, key=aggregate.__getitem__)
    models = fit(rows[rows.last_target < TEST_START])
    evidence = dict(dataset=DATASET_ID, source_sha256=RAW_SHA256,
                    protocol="retrospective_calendar_close", validation=scores, macro_mae=aggregate,
                    selected=selected, test=summarize(errors(test, predict(test, models))))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as target:
        json.dump({"version": VERSION, "models": models, "evaluation": evidence}, target, allow_nan=False)
    print(json.dumps({"selected": selected, "macro_mae": aggregate, "samples": [len(validation), len(test)],
                      "report": str(path)}, ensure_ascii=False))


if __name__ == "__main__":
    experiment()
