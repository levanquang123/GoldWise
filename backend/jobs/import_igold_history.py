import argparse
import csv
from datetime import date, datetime, timezone
from pathlib import Path
from typing import TextIO

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from backend.app.config import PROJECT_ROOT
from backend.app.database import create_database_engine
from backend.app.market import IGOLD, VIETNAM
from backend.app.tables import market_prices
from backend.jobs.collect_market import positive_decimal, sjc_product_id

WORKSPACE_SNAPSHOT = PROJECT_ROOT / "data/raw/iGoldVN/sjc_historical.csv"
LAST_CONFIRMED_DAY = date(2026, 11, 25)
IDENTITY_FIELDS = ("Thương hiệu", "Sản phẩm", "Khu vực", "Đơn vị (VND)")
DAY_FIELD = "Ngày (giờ Việt Nam)"
BUY_FIELD = "Giá mua chốt ngày"
SELL_FIELD = "Giá bán chốt ngày"


class MissingDailyClose(ValueError):
    pass


def parse_history(source: TextIO, through: date) -> dict:
    reader = csv.DictReader(source)
    if not set((*IDENTITY_FIELDS, DAY_FIELD, BUY_FIELD, SELL_FIELD)).issubset(reader.fieldnames or []):
        raise ValueError("iGold response is missing required CSV columns")
    rows = {}
    for row in reader:
        identity = tuple(row[field] for field in IDENTITY_FIELDS)
        if identity != ("SJC", "Miếng 1 lượng · cả loại 10 lượng, 1 kg", "Hồ Chí Minh", "LUONG"):
            raise ValueError("iGold CSV contains an unexpected product, region or unit")
        try:
            day = date.fromisoformat(row[DAY_FIELD])
        except (ValueError, TypeError):
            raise ValueError("iGold CSV contains an invalid date") from None
        if day > through:
            continue
        if row[BUY_FIELD] == "" or row[SELL_FIELD] == "":
            raise MissingDailyClose(f"incomplete iGold daily observation for {day}")
        buy = positive_decimal(row[BUY_FIELD], 2)
        sell = positive_decimal(row[SELL_FIELD], 2)
        if sell < buy or day in rows:
            raise ValueError(f"invalid or duplicate day: {day}")
        rows[day] = (buy, sell)
    if not rows:
        raise MissingDailyClose("no eligible daily observations")
    return rows


def read_history(path: Path, through: date) -> dict:
    with path.open(encoding="utf-8-sig", newline="") as source:
        return parse_history(source, through)


def store_history(connection: Connection, history: dict, available_at: datetime) -> int:
    product_id = sjc_product_id(connection)
    rows = [dict(product_id=product_id, source=IGOLD, business_date=day, observed_at=None,
                 available_at=available_at, buy_price=buy, sell_price=sell)
            for day, (buy, sell) in history.items()]
    command = insert(market_prices).values(rows).on_conflict_do_nothing(
        constraint="uq_market_quote",
    ).returning(market_prices.c.id)
    inserted = len(connection.execute(command).all())
    for saved in connection.execute(select(
        market_prices.c.business_date, market_prices.c.buy_price, market_prices.c.sell_price,
    ).where(market_prices.c.product_id == product_id, market_prices.c.source == IGOLD,
            market_prices.c.business_date.in_(history))):
        if history[saved.business_date] != (saved.buy_price, saved.sell_price):
            raise ValueError(f"stored history conflicts with source on {saved.business_date}")
    return inserted


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--file", type=Path, help="CSV exported after the last included day closed")
    parser.add_argument("--through", type=date.fromisoformat, help="Last confirmed day in that export")
    args = parser.parse_args()
    if (args.file is None) != (args.through is None):
        parser.error("--file and --through must be supplied together")
    now = datetime.now(timezone.utc)
    today = now.astimezone(VIETNAM).date()
    through = args.through or LAST_CONFIRMED_DAY
    if through >= today:
        raise ValueError("the supplied history cutoff is not before the current date")
    history = read_history(args.file or WORKSPACE_SNAPSHOT, through)
    if max(history) != through:
        raise ValueError("the CSV does not contain the requested last confirmed day")
    print(f"Validated {len(history)} iGold daily observations: {min(history)} to {max(history)}")
    if args.dry_run:
        return 0

    engine = create_database_engine()
    try:
        with engine.begin() as connection:
            inserted = store_history(connection, history, now)
        print(f"Imported {inserted} observations. Remaining days were already stored.")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
