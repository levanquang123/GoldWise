"""Apply the saved regressors using the same feature builder as training."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from ml.src.prepare import FEATURE_COLUMNS, LINEAR_FEATURE_COLUMNS, ROOT, make_samples


def forecast_saved_models(closes, models, *, artifact_root: Path = ROOT) -> dict[str, Decimal]:
    history = pd.DataFrame(
        [(row.business_date, float(row.buy_price), float(row.sell_price)) for row in closes],
        columns=["observation_date", "buy", "sell"],
    )
    features = make_samples(history).tail(1)
    result = {}
    for model in models:
        name = model.model_name
        columns = LINEAR_FEATURE_COLUMNS if name == "linear" else FEATURE_COLUMNS
        config = model.feature_config
        if tuple(config["features"]) != columns:
            raise ValueError(f"Feature order differs for {name}")
        path = artifact_root / model.artifact_path
        contents = path.read_bytes()
        if hashlib.sha256(contents).hexdigest() != config["artifact_sha256"]:
            raise ValueError(f"Artifact SHA-256 differs for {name}")
        values = features[list(columns)]
        if not np.isfinite(values.to_numpy()).all():
            raise ValueError("Inference features are incomplete")
        if name == "linear":
            weights = json.loads(contents)
            if tuple(weights["features"]) != columns:
                raise ValueError("Linear feature order differs from its saved weights")
            scaled = (values.to_numpy() - weights["mean"]) / weights["scale"]
            prediction = (scaled @ np.asarray(weights["coefficients"]) + weights["intercept"])[0]
        else:
            estimator = XGBRegressor()
            estimator.load_model(bytearray(contents))
            prediction = estimator.predict(values)[0]
        price = Decimal(str(float(prediction)))
        if not price.is_finite() or not Decimal(0) < price < Decimal(10) ** 18:
            raise ValueError(f"Invalid prediction from {name}")
        result[name] = price.quantize(Decimal("0.01"))
    return result
