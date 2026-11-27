import argparse
import csv
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from backend.app.config import PROJECT_ROOT
from backend.app.database import create_database_engine
from backend.app.market import IGOLD, VIETNAM
from backend.app.tables import market_prices
from backend.jobs.collect_market import positive_decimal, sjc_product_id

WORKSPACE_SNAPSHOT = PROJECT_ROOT / "data/raw/iGoldVN/sjc_historical.csv"
LAST_CONFIRMED_DAY = date(2026, 11, 25)


def read_history(path: Path, through: date) -> dict:
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            identity = (row["Thương hiệu"], row["Sản phẩm"], row["Khu vực"], row["Đơn vị (VND)"])
            if identity != ("SJC", "Miếng 1 lượng · cả loại 10 lượng, 1 kg", "Hồ Chí Minh", "LUONG"):
                raise ValueError("iGold CSV contains an unexpected product, region or unit")
            day = date.fromisoformat(row["Ngày (giờ Việt Nam)"])
            if day > through:
                continue
            buy = positive_decimal(row["Giá mua chốt ngày"], 2)
            sell = positive_decimal(row["Giá bán chốt ngày"], 2)
            if sell < buy or day in rows:
                raise ValueError(f"invalid or duplicate day: {day}")
            rows[day] = (buy, sell)
    if not rows:
        raise ValueError("no eligible daily observations")
    return rows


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
            product_id = sjc_product_id(connection)
            rows = [dict(product_id=product_id, source=IGOLD, business_date=day, observed_at=None,
                         available_at=now, buy_price=buy, sell_price=sell) for day, (buy, sell) in history.items()]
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
        print(f"Imported {inserted} observations. Remaining days were already stored.")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
