"""Run or score the private 20:00 forecast using only stored iGold closes."""

import argparse
import json
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database import DatabaseConfigError, create_database_engine
from backend.app.market import IGOLD, VIETNAM
from backend.app.tables import market_prices, ml_models, predictions, shadow_forecasts
from backend.jobs.collect_market import sjc_product_id
from backend.jobs.import_igold_history import MissingDailyClose
from backend.jobs.manage_forecasts import NAIVE, RUN_ID, close_at
from ml.src.shadow_model import BUNDLE, POLICY, predict


def closes_at_cutoff(connection, product_id, cutoff):
    vietnam_day = cutoff.astimezone(VIETNAM).date()
    days = [vietnam_day - timedelta(days=offset) for offset in range(30, 0, -1)]
    rows = connection.execute(select(market_prices).where(
        market_prices.c.product_id == product_id, market_prices.c.source == IGOLD,
        market_prices.c.business_date.in_(days), market_prices.c.observed_at.is_(None),
        market_prices.c.available_at <= cutoff,
    ).order_by(market_prices.c.business_date)).mappings().all()
    if ([row.business_date for row in rows] != days
            or any(row.available_at < close_at(row.business_date) for row in rows)):
        raise MissingDailyClose("30 eligible consecutive iGold closes ending yesterday are required")
    return rows


def active_slot(cutoff, now):
    return cutoff <= now < cutoff + timedelta(minutes=30)


def publish_private(connection, product_id, cutoff, model_path, *, apply):
    now = connection.scalar(select(func.clock_timestamp()))
    if now < cutoff or (apply and not active_slot(cutoff, now)):
        return "skipped"
    target = cutoff.astimezone(VIETNAM).date() + timedelta(days=1)
    closes = closes_at_cutoff(connection, product_id, cutoff)
    base = closes[-1]
    candidate = predict(closes, model_path)
    if not apply:
        print(f"policy={POLICY} mode=read-only target={target} base_date={base.business_date} "
              f"naive={base.buy_price} candidate={candidate}")
        return "checked"

    issued_at = connection.scalar(select(func.clock_timestamp()))
    if not active_slot(cutoff, issued_at):
        return "skipped"
    command = insert(shadow_forecasts).values(
        policy=POLICY, product_id=product_id, target_date=target, target_at=close_at(target),
        cutoff_at=cutoff, issued_at=issued_at, input_available_at=max(row.available_at for row in closes),
        base_price_id=base.id, naive_price=base.buy_price, candidate_price=candidate,
    ).on_conflict_do_nothing(index_elements=["policy", "product_id", "target_date"]).returning(shadow_forecasts.c.target_date)
    return "stored" if connection.scalar(command) is not None else "already_stored"


def direction(value, base):
    change = value - base
    return int(change > Decimal(1)) - int(change < Decimal(-1))


def report(connection, product_id, now):
    forecasts = shadow_forecasts.c
    actual = market_prices.alias("shadow_actual")
    updated = select(predictions.c.predicted_price).join(ml_models, predictions.c.model_id == ml_models.c.id).where(
        predictions.c.product_id == forecasts.product_id, predictions.c.target_date == forecasts.target_date,
        or_(predictions.c.publication_date.is_(None), predictions.c.publication_date == forecasts.target_date),
        predictions.c.issued_at >= forecasts.cutoff_at, predictions.c.issued_at <= now,
        ml_models.c.model_name == NAIVE, ml_models.c.version == RUN_ID,
    ).order_by(predictions.c.issued_at.desc(), predictions.c.id.desc()).limit(1).correlate(shadow_forecasts).scalar_subquery()
    rows = connection.execute(select(shadow_forecasts, actual.c.buy_price.label("actual_price"),
                                     updated.label("updated_price")).outerjoin(actual, and_(
        actual.c.product_id == forecasts.product_id, actual.c.source == IGOLD,
        actual.c.business_date == forecasts.target_date, actual.c.observed_at.is_(None),
        actual.c.available_at >= forecasts.target_at, actual.c.available_at <= now,
    )).where(forecasts.policy == POLICY, forecasts.product_id == product_id, forecasts.issued_at <= now)).mappings().all()
    due = [row for row in rows if row["target_at"] <= now]
    settled = [row for row in due if row["actual_price"] is not None]
    result = {"policy": POLICY, "issued": len(rows), "awaiting_actual": len(due) - len(settled), "settled": len(settled)}
    if settled:
        result["first_target"] = str(min(row["target_date"] for row in settled))
        result["last_target"] = str(max(row["target_date"] for row in settled))
        for name, column in (("naive", "naive_price"), ("xgb_return_relative", "candidate_price")):
            mae = sum(abs(row[column] - row["actual_price"]) for row in settled) / len(settled)
            correct = sum(direction(row[column], row["naive_price"]) == direction(row["actual_price"], row["naive_price"])
                          for row in settled)
            result[name] = {"mae_vnd": float(round(mae, 2)), "directional_accuracy_percent": round(100 * correct / len(settled), 2)}
        paired = [row for row in settled if row["updated_price"] is not None]
        if paired:
            result["paired_with_updated"] = {"samples": len(paired)}
            for column in ("naive_price", "candidate_price", "updated_price"):
                mae = sum(abs(row[column] - row["actual_price"]) for row in paired) / len(paired)
                result["paired_with_updated"][f"{column}_mae_vnd"] = float(round(mae, 2))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scheduled-ms", type=int, help="Scheduled 20:00 Vietnam instant as Unix milliseconds")
    parser.add_argument("--model", type=Path, default=BUNDLE)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--report", action="store_true")
    args = parser.parse_args()
    cutoff = None
    if not args.report:
        if args.scheduled_ms is None:
            parser.error("--scheduled-ms is required outside report mode")
        try:
            cutoff = datetime.fromtimestamp(args.scheduled_ms / 1000, timezone.utc)
        except (OverflowError, OSError, ValueError):
            parser.error("invalid scheduled time")
        if cutoff.astimezone(VIETNAM).time() != time(20):
            parser.error("the scheduled time must be exactly 20:00 Vietnam time")

    engine = None
    try:
        engine = create_database_engine()
        outcome = "checked"
        summary = None
        with engine.begin() as connection:
            if not args.apply:
                connection.execute(text("SET TRANSACTION READ ONLY"))
            product_id = sjc_product_id(connection)
            if not args.report:
                try:
                    outcome = publish_private(connection, product_id, cutoff, args.model, apply=args.apply)
                except MissingDailyClose:
                    outcome = "waiting_for_close"
            if args.report or (args.apply and outcome != "skipped"):
                summary = report(connection, product_id, connection.scalar(select(func.clock_timestamp())))
        if not args.report:
            print(f"status={outcome}", flush=True)
        if summary is not None:
            print(json.dumps(summary), flush=True)
        if outcome == "skipped":
            return 3
        return 2 if outcome == "waiting_for_close" else 0
    except (DatabaseConfigError, SQLAlchemyError, OSError, ValueError, KeyError) as error:
        print(f"status=error type={type(error).__name__}", flush=True)
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
