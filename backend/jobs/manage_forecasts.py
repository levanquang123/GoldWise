"""Register offline evidence, publish the selected forecast and reconcile actuals."""

import argparse
import hashlib
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from backend.app.config import PROJECT_ROOT
from backend.app.database import create_database_engine
from backend.app.evaluation import MODEL_NAMES, RESULTS, RUN_ID, Scores
from backend.app.forecasts import NAIVE
from backend.app.market import IGOLD, VIETNAM
from backend.app.tables import market_prices, ml_models, model_metrics, predictions
from backend.jobs.collect_market import sjc_product_id

ARTIFACTS = PROJECT_ROOT / "ml/artifacts" / RUN_ID


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register_run(connection: Connection) -> None:
    metadata = json.loads((ARTIFACTS / "metadata.json").read_text(encoding="utf-8"))
    metrics = json.loads((RESULTS / "metrics.json").read_text(encoding="utf-8"))
    selected = metrics["selected_by_validation_mae"]
    if (
        metadata["run_id"] != RUN_ID or metrics["run_id"] != RUN_ID
        or metrics["dataset_id"] != metadata["dataset_id"]
        or selected != metadata["selected_by_validation_mae"]
        or selected != min(MODEL_NAMES, key=lambda name: metrics["validation"][name]["mae"])
    ):
        raise ValueError("Run identity or validation selection differs across exported files")
    hashes = {name: file_hash(RESULTS / name) for name in ("backtest_predictions.csv", "backtest.png")}
    artifact_names = {NAIVE: None, "linear": "linear.json", "xgboost_v1": "xgboost_v1.ubj"}

    for name in MODEL_NAMES:
        filename = artifact_names[name]
        artifact = ARTIFACTS / filename if filename else None
        model = dict(
            model_name=name, version=RUN_ID, dataset_version=metadata["dataset_id"],
            trained_at=datetime.fromisoformat(metadata["trained_at_utc"]),
            artifact_path=artifact.relative_to(PROJECT_ROOT).as_posix() if artifact else None,
            feature_config={
                "features": metadata["features"][name], "selected": name == selected,
                "dataset_sha256": metadata["dataset_sha256"], "report_sha256": hashes,
                "artifact_sha256": file_hash(artifact) if artifact else None,
            },
        )
        connection.execute(insert(ml_models).values(**model).on_conflict_do_nothing(
            constraint="uq_ml_model_version",
        ))
        existing = connection.execute(select(ml_models).where(
            ml_models.c.model_name == name, ml_models.c.version == RUN_ID,
        )).mappings().one()
        if any(existing[key] != value for key, value in model.items()):
            raise ValueError(f"Model version {name}/{RUN_ID} already has different metadata")

        evaluation = dict(
            model_id=existing["id"],
            test_start=date.fromisoformat(metrics["test_first_target"]),
            test_end=date.fromisoformat(metrics["test_last_target"]),
            sample_count=metrics["test_sample_count"],
            validation=Scores.model_validate(metrics["validation"][name]).model_dump(),
            test=Scores.model_validate(metrics["test"][name]).model_dump(),
        )
        connection.execute(insert(model_metrics).values(**evaluation).on_conflict_do_nothing(
            index_elements=[model_metrics.c.model_id],
        ))
        saved = connection.execute(select(model_metrics).where(
            model_metrics.c.model_id == existing["id"],
        )).mappings().one()
        if dict(saved) != evaluation:
            raise ValueError(f"Model version {name}/{RUN_ID} already has different metrics")


def close_at(day: date) -> datetime:
    return datetime.combine(day + timedelta(days=1), time.min, tzinfo=VIETNAM)


def eligible_closes(product_id, checked_at: datetime):
    return select(market_prices).where(
        market_prices.c.product_id == product_id, market_prices.c.source == IGOLD,
        market_prices.c.observed_at.is_(None), market_prices.c.available_at <= checked_at,
    )


def publish_rolling(connection: Connection, checked_at: datetime) -> int | None:
    today = checked_at.astimezone(VIETNAM).date()
    base_date = today - timedelta(days=1)
    product_id = sjc_product_id(connection)
    model_id = connection.scalar(select(ml_models.c.id).where(
        ml_models.c.version == RUN_ID, ml_models.c.model_name == NAIVE,
        ml_models.c.feature_config["selected"].as_boolean().is_(True),
    ))
    if model_id is None:
        raise ValueError("Validation-selected Naive model has not been registered")
    closes = eligible_closes(product_id, checked_at)
    base = connection.execute(closes.where(
        market_prices.c.business_date == base_date, market_prices.c.available_at >= close_at(base_date),
    )).mappings().one_or_none()
    if base is None:
        raise ValueError(f"No eligible iGold close for {base_date}")
    targets = [today + timedelta(days=offset) for offset in range(3)]
    closed = set(connection.scalars(closes.with_only_columns(market_prices.c.business_date).where(
        market_prices.c.business_date.in_(targets),
    )))
    rows = [dict(product_id=product_id, model_id=model_id, base_price_id=base.id,
                 predicted_price=base.buy_price, predicted_sell_price=base.sell_price,
                 publication_date=today, target_date=day, target_at=close_at(day), issued_at=checked_at)
            for day in targets if day not in closed]
    if rows:
        connection.execute(insert(predictions).values(rows).on_conflict_do_nothing(
            constraint="uq_prediction_period",
        ))
    return connection.execute(select(predictions.c.id).where(
        predictions.c.product_id == product_id, predictions.c.model_id == model_id,
        predictions.c.target_date == today, predictions.c.publication_date == today,
    )).scalar_one_or_none()


def publish(connection: Connection, *, now: datetime | None = None) -> tuple[int | None, str]:
    checked_at = now or connection.scalar(select(func.clock_timestamp()))
    today = checked_at.astimezone(VIETNAM).date()
    target_at = close_at(today)
    base_date = today - timedelta(days=1)
    product_id = sjc_product_id(connection)
    model_id = connection.scalar(select(ml_models.c.id).where(
        ml_models.c.version == RUN_ID, ml_models.c.model_name == NAIVE,
        ml_models.c.feature_config["selected"].as_boolean().is_(True),
    ))
    if model_id is None:
        return None, "Validation-selected Naive model has not been registered"

    existing = connection.scalar(select(predictions.c.id).where(
        predictions.c.product_id == product_id, predictions.c.model_id == model_id,
        predictions.c.target_date == today, predictions.c.publication_date.is_(None),
    ))
    if existing is not None:
        return existing, "already published"

    closes = eligible_closes(product_id, checked_at)
    base = connection.execute(closes.where(
        market_prices.c.business_date == base_date, market_prices.c.available_at >= close_at(base_date),
    )).mappings().one_or_none()
    if base is None:
        return None, f"No eligible iGold close for {base_date}"
    if connection.execute(closes.where(market_prices.c.business_date == today)).first() is not None:
        return None, "Target close is already present"

    command = insert(predictions).values(
        product_id=product_id, model_id=model_id, base_price_id=base.id, predicted_price=base.buy_price,
        target_date=today, target_at=target_at, issued_at=now or func.statement_timestamp(),
    ).on_conflict_do_nothing(constraint="uq_prediction_period").returning(predictions.c.id)
    prediction_id = connection.scalar(command)
    if prediction_id is not None:
        return prediction_id, "published"
    return connection.scalar(select(predictions.c.id).where(
        predictions.c.product_id == product_id, predictions.c.model_id == model_id,
        predictions.c.target_date == today, predictions.c.publication_date.is_(None),
    )), "already published"


def publish_comparisons(connection: Connection, primary_id: int, *, now: datetime | None = None) -> str:
    from ml.src.inference import forecast_saved_models

    checked_at = now or connection.scalar(select(func.clock_timestamp()))
    primary = connection.execute(select(predictions).where(
        predictions.c.id == primary_id,
    ).with_for_update()).mappings().one()
    target = primary.target_date
    if checked_at < primary.issued_at or checked_at >= primary.target_at:
        return "Target is outside the publication window"
    if primary.publication_date is not None and primary.publication_date != target:
        return "Comparison models are validated for today's buy price only"
    closes_query = eligible_closes(primary.product_id, checked_at)
    if connection.execute(closes_query.where(market_prices.c.business_date == target)).first():
        return "Target close is already present"
    comparison_models = connection.execute(select(ml_models).where(
        ml_models.c.version == RUN_ID, ml_models.c.model_name.in_(("linear", "xgboost_v1")),
    )).mappings().all()
    if len(comparison_models) != 2:
        raise ValueError("Both comparison models must be registered")
    existing = set(connection.scalars(select(predictions.c.model_id).where(
        predictions.c.product_id == primary.product_id, predictions.c.target_date == target,
        predictions.c.publication_date == primary.publication_date,
        predictions.c.model_id.in_([model.id for model in comparison_models]),
    )))
    pending = [model for model in comparison_models if model.id not in existing]
    if not pending:
        return "Both ML forecasts already published"
    expected_days = [target - timedelta(days=days) for days in range(30, 0, -1)]
    closes = connection.execute(closes_query.where(
        market_prices.c.business_date.in_(expected_days),
    ).order_by(market_prices.c.business_date)).mappings().all()
    if (
        [row.business_date for row in closes] != expected_days
        or any(row.available_at < close_at(row.business_date) for row in closes)
        or closes[-1].id != primary.base_price_id
    ):
        return "ML forecasts require 30 consecutive eligible iGold closes ending at the primary base"
    prices = forecast_saved_models(closes, pending)
    for model in pending:
        connection.execute(insert(predictions).values(
            product_id=primary.product_id, model_id=model.id, base_price_id=primary.base_price_id,
            predicted_price=prices[model.model_name], target_date=target, target_at=primary.target_at,
            publication_date=primary.publication_date,
            issued_at=now or func.statement_timestamp(),
        ).on_conflict_do_nothing(constraint="uq_prediction_period"))
    return f"Published {len(pending)} ML forecast(s)"


def reconcile(connection: Connection, *, now: datetime | None = None) -> int:
    checked_at = now or connection.scalar(select(func.clock_timestamp()))
    price = market_prices.alias("actual_close")
    match = select(price.c.id).where(
        price.c.product_id == predictions.c.product_id, price.c.source == IGOLD,
        price.c.observed_at.is_(None), price.c.business_date == predictions.c.target_date,
        price.c.available_at >= predictions.c.target_at, price.c.available_at <= checked_at,
    ).correlate(predictions).scalar_subquery()
    command = update(predictions).where(
        predictions.c.actual_price_id.is_(None), predictions.c.target_at <= checked_at, match.is_not(None),
    ).values(actual_price_id=match).returning(predictions.c.id)
    return len(connection.scalars(command).all())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["register", "publish", "reconcile"])
    args = parser.parse_args()
    engine = create_database_engine()
    try:
        with engine.begin() as connection:
            if args.action == "register":
                register_run(connection)
                print(f"Registered evaluation evidence: {RUN_ID}")
            elif args.action == "publish":
                prediction_id, message = publish(connection)
                print(f"Forecast {prediction_id}: {message}" if prediction_id else message)
                if prediction_id is not None:
                    print(publish_comparisons(connection, prediction_id))
                return int(prediction_id is None and message != "already published")
            else:
                print(f"Actuals linked: {reconcile(connection)}")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
