import argparse
import json
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from os import getenv
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database import DatabaseConfigError, create_database_engine
from backend.app.market import VIETNAM
from backend.app.tables import forecast_daily_fetches, market_prices
from backend.jobs.collect_market import sjc_product_id
from backend.jobs.import_igold_history import MissingDailyClose, store_history
from backend.jobs.manage_forecasts import close_at, eligible_closes, publish_comparisons, publish_rolling, reconcile

IGOLD_HISTORY_URL = "https://api.igoldvn.com/api/v1/public/prices/history"
IGOLD_PRODUCT = "sjc-gold-bar-1l-hcm"
HISTORY_RANGE = "7d"
MAX_HISTORY_BYTES = 64 * 1024


def fetch_daily_close() -> bytes:
    params = {"product": IGOLD_PRODUCT, "range": HISTORY_RANGE}
    request = Request(
        f"{IGOLD_HISTORY_URL}?{urlencode(params)}",
        headers={"Accept": "application/json", "User-Agent": "GoldWise/0.1"},
    )
    with urlopen(request, timeout=8) as response:
        body = response.read(MAX_HISTORY_BYTES + 1)
    if len(body) > MAX_HISTORY_BYTES:
        raise ValueError("iGold history exceeds the maximum response size")
    return body


def parse_daily_close(body: bytes, day: date, available_at: datetime) -> tuple[int, int, datetime]:
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        raise ValueError("iGold history is not valid JSON") from None
    if not isinstance(payload, dict) or payload.get("success") is not True or payload.get("statusCode") != 200:
        raise ValueError("iGold history did not report success")
    data = payload.get("data")
    if (
        not isinstance(data, dict) or data.get("version") != "1"
        or data.get("range") != HISTORY_RANGE or data.get("interval") != "1d"
        or not isinstance(data.get("points"), list)
    ):
        raise ValueError("iGold history has an unexpected version, range or interval")
    product = data.get("product")
    expected = {"id": IGOLD_PRODUCT, "source": "sjc", "branch": "ho-chi-minh", "currency": "VND", "unit": "luong"}
    if not isinstance(product, dict) or any(product.get(key) != value for key, value in expected.items()):
        raise ValueError("iGold history has an unexpected product, region or unit")

    selected = None
    for point in data["points"]:
        try:
            raw_date = point.get("date") if isinstance(point, dict) else None
            point_day = date.fromisoformat(raw_date)
            if point_day.isoformat() != raw_date:
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("iGold history contains an invalid observation date") from None
        if point_day == day:
            if selected is not None:
                raise ValueError("iGold history contains duplicate observations for the expected date")
            selected = point

    if selected is None:
        raise MissingDailyClose("expected date is absent")
    if not {"buy", "sell", "publishedAt"}.issubset(selected):
        raise ValueError("iGold history is missing required observation fields")
    buy, sell = selected["buy"], selected["sell"]
    if buy is None or sell is None:
        raise MissingDailyClose("expected date has an incomplete quote")
    if type(buy) is not int or type(sell) is not int or not 0 < buy <= sell < 10**18:
        raise ValueError("iGold history contains invalid VND prices")
    try:
        published_at = datetime.fromisoformat(selected["publishedAt"])
        if published_at.utcoffset() is None or published_at > available_at:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("iGold history contains an invalid publication timestamp") from None
    return buy, sell, published_at


def production_time(engine: Engine) -> datetime:
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        return connection.scalar(select(func.clock_timestamp())).astimezone(timezone.utc)


def in_morning_slot(scheduled_ms: int, now: datetime) -> bool:
    scheduled = datetime.fromtimestamp(scheduled_ms / 1000, VIETNAM)
    local = now.astimezone(VIETNAM)
    return (scheduled.date() == local.date() and scheduled.hour == 9 and scheduled.minute == 30
            and time(9, 30) <= local.time() < time(10))


def reserve_fetch(connection: Connection, target: date, now: datetime) -> str:
    day = target - timedelta(days=1)
    product_id = sjc_product_id(connection)
    existing = connection.execute(eligible_closes(product_id, now).where(
        market_prices.c.business_date == day, market_prices.c.available_at >= close_at(day),
    )).first()
    if existing is not None:
        return "stored"
    command = insert(forecast_daily_fetches).values(publication_date=target).on_conflict_do_nothing().returning(
        forecast_daily_fetches.c.publication_date,
    )
    return "reserved" if connection.scalar(command) is not None else "already_requested"


def apply_daily_close(connection: Connection, target: date, history: dict, available_at: datetime) -> int:
    checked_at = connection.scalar(select(func.clock_timestamp()))
    if checked_at.astimezone(VIETNAM).date() != target:
        raise ValueError("the forecast target changed during the run")
    return store_history(connection, history, available_at)


def publish_morning(engine: Engine, target: date, inserted: int) -> None:
    use_rolling_models = getenv("FORECAST_ROLLING_MODELS") == "1"
    with engine.begin() as connection:
        checked_at = connection.scalar(select(func.clock_timestamp()))
        if checked_at.astimezone(VIETNAM).date() != target:
            raise ValueError("the forecast target changed during the run")
        linked = reconcile(connection, now=checked_at)
        if use_rolling_models:
            from backend.jobs.rolling_models import publish

            outcome = publish(connection, checked_at)
        else:
            forecast_id = publish_rolling(connection, checked_at)
    if use_rolling_models:
        print(f"status=complete target={target} stored={inserted} linked={linked} {outcome}", flush=True)
        return
    print(f"status=complete target={target} stored={inserted} linked={linked} forecast_id={forecast_id}", flush=True)
    if forecast_id is not None:
        try:
            with engine.begin() as connection:
                comparisons = publish_comparisons(connection, forecast_id)
            print(f"stage=comparison {comparisons}", flush=True)
        except (OSError, ValueError, SQLAlchemyError) as error:
            print(f"stage=comparison status=error type={type(error).__name__}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check yesterday's iGold close and prepare SJC forecasts")
    parser.add_argument("--apply", action="store_true", help="Store the close, reconcile and publish in Supabase")
    parser.add_argument("--production-clock", action="store_true", help="Use Supabase time instead of the local clock")
    parser.add_argument("--scheduled-ms", type=int, help="Scheduled 09:30 Vietnam instant as Unix milliseconds")
    parser.add_argument("--input", type=Path, help="Validate an existing JSON response without calling iGold")
    args = parser.parse_args()
    if args.apply and (args.scheduled_ms is None or args.input is not None):
        parser.error("--apply requires --scheduled-ms and uses the scheduled source response")
    if not args.apply and args.input is None:
        parser.error("read-only validation requires --input pointing to a saved response")
    engine = None
    try:
        if args.production_clock or args.apply:
            engine = create_database_engine()
        started_at = production_time(engine) if engine is not None else datetime.now(timezone.utc)
        target = started_at.astimezone(VIETNAM).date()
        day = target - timedelta(days=1)
        if args.apply:
            if not in_morning_slot(args.scheduled_ms, started_at):
                print("status=skipped outside the scheduled 09:30 window", flush=True)
                return 3
            with engine.begin() as connection:
                reservation = reserve_fetch(connection, target, started_at)
            if reservation == "already_requested":
                print(f"status=already_requested target={target}", flush=True)
                return 4
            if reservation == "stored":
                publish_morning(engine, target, 0)
                return 0
        body = args.input.read_bytes() if args.input is not None else fetch_daily_close()
        available_at = production_time(engine) if engine is not None else datetime.now(timezone.utc)
        if available_at.astimezone(VIETNAM).date() != target:
            raise ValueError("the forecast target changed during the download")
        buy, sell, published_at = parse_daily_close(body, day, available_at)
        print(f"close_date={day} buy={buy} sell={sell} published_at={published_at.isoformat()} "
              f"fetched_at={available_at.isoformat()} "
              f"sha256={sha256(body).hexdigest()}", flush=True)
        if not args.apply:
            print("status=checked mode=read-only")
            return 0

        with engine.begin() as connection:
            inserted = apply_daily_close(connection, target, {day: (buy, sell)}, available_at)
        publish_morning(engine, target, inserted)
        return 0
    except MissingDailyClose as error:
        print(f"status=waiting_for_close date={day} detail={error}")
        return 2
    except HTTPError as error:
        retry_after = error.headers.get("Retry-After", "") if error.headers is not None else ""
        message = f"status=error source=igold http_status={error.code}"
        if error.code == 429 and retry_after.isascii() and retry_after.isdecimal():
            message += f" retry_after_seconds={retry_after}"
        print(message)
    except (DatabaseConfigError, SQLAlchemyError) as error:
        print(f"status=error database={type(error).__name__}")
    except ValueError as error:
        print(f"status=error detail={error}")
    except OSError as error:
        print(f"status=error detail={type(error).__name__}")
    finally:
        if engine is not None:
            engine.dispose()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
