"""Frozen two-calendar-day XGBoost return candidate for the private evening trial."""

import base64
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from ml.src.prepare import RAW_SHA256, RELATIVE_FEATURE_COLUMNS, ROOT, make_relative_samples, source_history

POLICY = "sjc-evening-igold-v1"
MODEL_SHA256 = "927c5afa75488710a7ae8575bfb53d361d4941546abe6809a53e7a9c82cbbd0f"
BUNDLE = ROOT / "ml/artifacts" / POLICY / "shadow-model.json"
PARAMETERS = {
    "max_depth": 2, "n_estimators": 120, "learning_rate": 0.05, "objective": "reg:squarederror",
    "tree_method": "hist", "reg_lambda": 1.0, "random_state": 42, "n_jobs": 1,
}


def build_bundle(path: Path = BUNDLE) -> None:
    history = make_relative_samples(source_history())
    # The input is D-1 and the label is the SJC buy close on D+1. The audited
    # iGold training snapshot is contiguous, so two rows are two calendar days.
    future_buy = history.buy.shift(-2)
    rows = history.assign(target_return=future_buy / history.buy - 1).dropna(
        subset=[*RELATIVE_FEATURE_COLUMNS, "target_return"],
    )
    estimator = XGBRegressor(**PARAMETERS).fit(rows[list(RELATIVE_FEATURE_COLUMNS)], rows.target_return)
    model = estimator.get_booster().save_raw(raw_format="ubj")
    digest = hashlib.sha256(model).hexdigest()
    if digest != MODEL_SHA256:
        raise ValueError("Rebuilt artifact differs from the frozen policy")
    payload = {"policy": POLICY, "features": RELATIVE_FEATURE_COLUMNS, "raw_sha256": RAW_SHA256,
               "training_samples": len(rows), "parameters": PARAMETERS, "sha256": digest,
               "model": base64.b64encode(model).decode("ascii")}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as bundle:
        json.dump(payload, bundle, indent=2)
    print(f"policy={POLICY} samples={len(rows)} artifact_sha256={digest}")


def predict(closes, path: Path) -> Decimal:
    payload = json.loads(path.read_text(encoding="utf-8"))
    model = base64.b64decode(payload["model"], validate=True)
    if (payload["policy"] != POLICY or tuple(payload["features"]) != RELATIVE_FEATURE_COLUMNS
            or payload["raw_sha256"] != RAW_SHA256 or payload["sha256"] != MODEL_SHA256
            or hashlib.sha256(model).hexdigest() != MODEL_SHA256):
        raise ValueError("The shadow model bundle does not match the frozen policy")
    history = pd.DataFrame(
        [(row.business_date, float(row.buy_price), float(row.sell_price)) for row in closes],
        columns=["observation_date", "buy", "sell"],
    )
    values = make_relative_samples(history).tail(1)[list(RELATIVE_FEATURE_COLUMNS)]
    if not np.isfinite(values.to_numpy()).all():
        raise ValueError("The shadow model has incomplete features")
    estimator = XGBRegressor(n_jobs=1)
    estimator.load_model(bytearray(model))
    expected_return = float(estimator.predict(values)[0])
    price = closes[-1].buy_price * Decimal(str(1 + expected_return))
    if not price.is_finite() or not Decimal(0) < price < Decimal(10) ** 18:
        raise ValueError("Invalid shadow prediction")
    return price.quantize(Decimal("0.01"))


if __name__ == "__main__":
    build_bundle()
