"""Verify an already published SJC forecast using only stored inputs."""

import argparse
import base64
import json
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import or_, select, text

from backend.app.database import create_database_engine
from backend.app.evaluation import RUN_ID
from backend.app.market import IGOLD
from backend.app.tables import market_prices, ml_models, predictions
from backend.jobs.collect_market import sjc_product_id
from ml.src.inference import forecast_saved_models


def replay(target: date, bundle: Path | None) -> None:
    expected_days = [target - timedelta(days=offset) for offset in range(30, 0, -1)]
    engine = create_database_engine()
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            product_id = sjc_product_id(connection)
            forecasts = connection.execute(select(
                predictions.c.issued_at, predictions.c.predicted_price,
                ml_models.c.model_name, ml_models.c.artifact_path, ml_models.c.feature_config,
            ).join(ml_models, predictions.c.model_id == ml_models.c.id).where(
                predictions.c.product_id == product_id, predictions.c.target_date == target,
                or_(predictions.c.publication_date.is_(None), predictions.c.publication_date == target),
                ml_models.c.version == RUN_ID, ml_models.c.model_name.in_(("linear", "xgboost_v1")),
            ).distinct(ml_models.c.model_name).order_by(
                ml_models.c.model_name, predictions.c.issued_at.desc(), predictions.c.id.desc(),
            )).all()
            if {row.model_name for row in forecasts} != {"linear", "xgboost_v1"} or len(forecasts) != 2:
                raise ValueError("Expected both published comparison forecasts")
            closes = connection.execute(select(
                market_prices.c.business_date, market_prices.c.buy_price, market_prices.c.sell_price,
            ).where(
                market_prices.c.product_id == product_id, market_prices.c.source == IGOLD,
                market_prices.c.observed_at.is_(None),
                market_prices.c.business_date.in_(expected_days),
                market_prices.c.available_at <= min(row.issued_at for row in forecasts),
            ).order_by(market_prices.c.business_date)).all()
    finally:
        engine.dispose()
    if [row.business_date for row in closes] != expected_days:
        raise ValueError("Expected 30 consecutive closes available before publication")

    if bundle is None:
        computed = forecast_saved_models(closes, forecasts)
    else:
        payload = json.loads(bundle.read_text(encoding="utf-8"))
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            for model in forecasts:
                artifact = (root / model.artifact_path).resolve()
                if not artifact.is_relative_to(root):
                    raise ValueError("Unexpected registered artifact path")
                artifact.parent.mkdir(parents=True, exist_ok=True)
                artifact.write_bytes(base64.b64decode(payload[artifact.name], validate=True))
            computed = forecast_saved_models(closes, forecasts, artifact_root=root)

    for row in forecasts:
        actual = computed[row.model_name]
        if actual != row.predicted_price:
            raise ValueError(f"{row.model_name} differs: computed {actual}, saved {row.predicted_price}")
        print(f"{row.model_name}={actual} match=true")
    print(f"status=verified target={target} closes={len(closes)} mode=read-only")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=date.fromisoformat)
    parser.add_argument("--model-bundle", type=Path, help="Private JSON with Base64-encoded model files")
    args = parser.parse_args()
    replay(args.target, args.model_bundle)


if __name__ == "__main__":
    main()
