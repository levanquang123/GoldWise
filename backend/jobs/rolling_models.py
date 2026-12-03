"""Register a frozen rolling experiment and publish its nine model/day pairs."""

import argparse
import gzip
import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from backend.app.database import create_database_engine
from backend.app.evaluation import MODEL_NAMES, ROLLING_VERSION
from backend.app.market import VIETNAM
from backend.app.tables import market_prices, ml_models, predictions, rolling_model_bundles
from backend.jobs.collect_market import sjc_product_id
from backend.jobs.manage_forecasts import close_at, eligible_closes


def register(connection, path: Path):
    content = path.read_bytes()
    bundle = json.loads(content)
    evidence = bundle["evaluation"]
    expected_cells = {(side, horizon) for side in ("buy", "sell") for horizon in (1, 2, 3)}
    if (bundle["version"] != ROLLING_VERSION or evidence["selected"] != "naive"
            or min(MODEL_NAMES, key=evidence["macro_mae"].__getitem__) != "naive"
            or set(bundle["models"]) != set(MODEL_NAMES[1:])):
        raise ValueError("Unexpected rolling model selection or bundle version")
    for split in ("validation", "test"):
        for name in MODEL_NAMES:
            cells = evidence[split][name]
            if len(cells) != 6 or {(cell["side"], cell["horizon"]) for cell in cells} != expected_cells:
                raise ValueError("Expected six evaluation groups per model")
    digest = hashlib.sha256(content).hexdigest()
    connection.execute(insert(rolling_model_bundles).values(version=ROLLING_VERSION, sha256=digest,
                       artifact=gzip.compress(content, mtime=0), evaluation=evidence).on_conflict_do_nothing())
    if connection.scalar(select(rolling_model_bundles.c.sha256).where(
        rolling_model_bundles.c.version == ROLLING_VERSION,
    )) != digest:
        raise ValueError("A different bundle already uses this immutable version")
    for name in MODEL_NAMES:
        connection.execute(insert(ml_models).values(model_name=name, version=ROLLING_VERSION,
                           trained_at=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc),
                           dataset_version=evidence["dataset"], feature_config={"selected": name == "naive"})
                           .on_conflict_do_nothing(constraint="uq_ml_model_version"))


def forecast_pairs(closes, bundle):
    import pandas as pd
    from ml.src.rolling import feature_rows, predict

    content = gzip.decompress(bundle.artifact)
    if hashlib.sha256(content).hexdigest() != bundle.sha256:
        raise ValueError("Rolling bundle hash mismatch")
    history = pd.DataFrame([(r.business_date, float(r.buy_price), float(r.sell_price)) for r in closes],
                           columns=["observation_date", "buy", "sell"])
    projected = predict(feature_rows(history).tail(1), json.loads(content)["models"])
    return {name: {horizon: (Decimal(str(float(buy[0]))), Decimal(str(float(sell[0]))))
                   for horizon, (buy, sell) in horizons.items()}
            for name, horizons in projected.items() if name != "naive"}


def publish(connection, checked_at):
    today = checked_at.astimezone(VIETNAM).date()
    product_id = sjc_product_id(connection)
    calendar = [today - timedelta(days=offset) for offset in range(30, 0, -1)]
    eligible = eligible_closes(product_id, checked_at)
    closes = connection.execute(eligible.where(market_prices.c.business_date.in_(calendar))
                                .order_by(market_prices.c.business_date)).mappings().all()
    closes = [r for r in closes if r.available_at >= close_at(r.business_date)]
    if not closes or closes[-1].business_date != calendar[-1]:
        raise ValueError("Yesterday's iGold close is unavailable")
    base = closes[-1]
    ids = dict(connection.execute(select(ml_models.c.model_name, ml_models.c.id).where(
        ml_models.c.version == ROLLING_VERSION,
    )).all())
    if set(ids) != set(MODEL_NAMES):
        raise ValueError("Rolling model metadata is not registered")
    pairs = {"naive": {h: (base.buy_price, base.sell_price) for h in (1, 2, 3)}}
    if [r.business_date for r in closes] == calendar:
        bundle = connection.execute(select(rolling_model_bundles.c.artifact, rolling_model_bundles.c.sha256).where(
            rolling_model_bundles.c.version == ROLLING_VERSION,
        )).one()
        pairs.update(forecast_pairs(closes, bundle))
    targets = [today + timedelta(days=offset) for offset in range(3)]
    settled = set(connection.scalars(eligible.with_only_columns(market_prices.c.business_date).where(
        market_prices.c.business_date.in_(targets),
    )))
    rows, invalid = [], 0
    for model, horizons in pairs.items():
        for horizon, (buy, sell) in horizons.items():
            day = targets[horizon - 1]
            if day in settled:
                continue
            if not (buy.is_finite() and sell.is_finite() and 0 < buy <= sell < Decimal(10) ** 18):
                invalid += 1
                continue
            rows.append(dict(model_id=ids[model], product_id=product_id, base_price_id=base.id,
                             predicted_price=buy, predicted_sell_price=sell, issued_at=checked_at,
                             publication_date=today, target_date=day, target_at=close_at(day)))
    inserted = 0
    if rows:
        inserted = len(connection.execute(insert(predictions).values(rows).on_conflict_do_nothing(
            constraint="uq_prediction_period",
        ).returning(predictions.c.id)).all())
    return f"version={ROLLING_VERSION} eligible={len(rows)} new={inserted} gap={len(closes) != 30} invalid={invalid}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    engine = create_database_engine()
    try:
        with engine.begin() as connection:
            register(connection, parser.parse_args().bundle)
    finally:
        engine.dispose()
