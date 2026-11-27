import json
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from backend.app.database import create_database_engine
from backend.app.market import FRANKFURTER, GOLD_API, OFFICIAL_SJC, SJC_PRODUCT, VIETNAM
from backend.app.tables import external_prices, market_prices, products

SJC_URL = "https://www.sjc.com.vn/GoldPrice/Services/PriceService.ashx"
XAU_URL = "https://api.gold-api.com/price/XAU"
FX_URL = "https://api.frankfurter.dev/v2/rates?base=USD&quotes=VND"


def fetch_json(url: str, *, data: bytes | None = None, referer: str | None = None):
    headers = {"Accept": "application/json", "User-Agent": "GoldWise/0.1"}
    if referer:
        headers["Referer"] = referer
    request = Request(url, data=data, headers=headers)
    for attempt in range(2):
        try:
            with urlopen(request, timeout=8) as response:
                body = response.read(262145)
                if len(body) > 262144:
                    raise ValueError("response exceeds documented market payload size")
            return json.loads(body, parse_float=Decimal), datetime.now(timezone.utc)
        except HTTPError as error:
            if error.code < 500 or attempt:
                raise
        except (URLError, TimeoutError):
            if attempt:
                raise
        sleep(1)


def positive_decimal(value, places: int) -> Decimal:
    if not isinstance(value, (int, Decimal, str)) or isinstance(value, bool):
        raise ValueError("price must be numeric")
    try:
        number = Decimal(value)
        if not number.is_finite() or not 0 < number < Decimal(10) ** (20 - places):
            raise ValueError("price outside storage range")
        number = number.quantize(Decimal(10) ** -places)
        if not number:
            raise ValueError("price rounds to zero")
        return number
    except InvalidOperation:
        raise ValueError("invalid price") from None


def sjc_product_id(connection: Connection):
    fields = [products.c[name] == value for name, value in SJC_PRODUCT.items()]
    product_id = connection.scalar(select(products.c.id).where(*fields))
    if product_id is None:
        raise ValueError("SJC HCM catalog product is missing")
    return product_id


def sjc_quote():
    payload, received = fetch_json(SJC_URL, data=b"", referer="https://www.sjc.com.vn/")
    if payload["success"] is not True:
        raise ValueError("SJC reported an unsuccessful request")
    observed = datetime.strptime(payload["latestDate"], "%H:%M %d/%m/%Y").replace(tzinfo=VIETNAM)
    matching = [row for row in payload["data"] if (
        row["BranchName"] == "Hồ Chí Minh" and row["TypeName"] == "Vàng SJC 1L, 10L, 1KG"
    )]
    if len(matching) != 1 or observed > received:
        raise ValueError("SJC product, region or timestamp cannot be verified")
    row = matching[0]
    buy = positive_decimal(row["BuyValue"], 2)
    sell = positive_decimal(row["SellValue"], 2)
    if sell < buy:
        raise ValueError("SJC sell price is below buy price")
    return dict(source=OFFICIAL_SJC, business_date=observed.date(), observed_at=observed,
                available_at=received, buy_price=buy, sell_price=sell)


def spot_quote():
    payload, received = fetch_json(XAU_URL)
    if payload["symbol"] != "XAU" or payload["currency"] != "USD":
        raise ValueError("unexpected spot symbol or currency")
    observed = datetime.fromisoformat(payload["updatedAt"])
    if observed.utcoffset() is None or observed > received:
        raise ValueError("invalid spot timestamp")
    return dict(series_code="XAU_USD", source=GOLD_API, business_date=observed.astimezone(VIETNAM).date(),
                observed_at=observed, available_at=received, value=positive_decimal(payload["price"], 8))


def fx_quote():
    payload, received = fetch_json(FX_URL)
    if len(payload) != 1 or payload[0]["base"] != "USD" or payload[0]["quote"] != "VND":
        raise ValueError("unexpected FX currency pair")
    observed_day = date.fromisoformat(payload[0]["date"])
    if observed_day > received.astimezone(VIETNAM).date():
        raise ValueError("invalid FX reference date")
    return dict(series_code="USD_VND", source=FRANKFURTER, business_date=observed_day,
                observed_at=None, available_at=received, value=positive_decimal(payload[0]["rate"], 8))


def save_snapshot(connection: Connection, name: str, quote: dict) -> bool:
    if name == OFFICIAL_SJC:
        product_id = sjc_product_id(connection)
        cmd = insert(market_prices).values(product_id=product_id, **quote).on_conflict_do_nothing(
            constraint="uq_market_quote",
        ).returning(market_prices.c.id)
        inserted = connection.scalar(cmd)
        if inserted is None:
            saved = connection.execute(select(market_prices.c.buy_price, market_prices.c.sell_price).where(
                market_prices.c.product_id == product_id, market_prices.c.source == OFFICIAL_SJC,
                market_prices.c.business_date == quote["business_date"],
                market_prices.c.observed_at == quote["observed_at"],
            )).one()
            if tuple(saved) != (quote["buy_price"], quote["sell_price"]):
                raise ValueError("SJC published conflicting prices with the same timestamp")
        return inserted is not None
    cmd = insert(external_prices).values(**quote).on_conflict_do_nothing(
        constraint="uq_external_quote",
    ).returning(external_prices.c.id)
    return connection.scalar(cmd) is not None


def main() -> int:
    engine = create_database_engine()
    errors = 0
    try:
        for name, fetch in [(OFFICIAL_SJC, sjc_quote), (GOLD_API, spot_quote), (FRANKFURTER, fx_quote)]:
            try:
                quote = fetch()
                with engine.begin() as connection:
                    inserted = save_snapshot(connection, name, quote)
                print(f"{name}: {'stored' if inserted else 'already stored'} ({quote['business_date']})")
            except (OSError, KeyError, ValueError, TypeError) as error:
                print(f"{name}: collection failed ({type(error).__name__}), previous observations preserved.")
                errors += 1
    finally:
        engine.dispose()
    return int(errors > 0)


if __name__ == "__main__":
    raise SystemExit(main())
