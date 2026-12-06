from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database import DBSession
from backend.app.tables import external_prices, market_prices, products

router = APIRouter(prefix="/market", tags=["Thị trường"])
VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")
SJC_PRODUCT = {
    "name": "Vàng miếng SJC 1L/10L/1KG", "brand": "SJC",
    "gold_type": "Vàng miếng", "region": "TP. Hồ Chí Minh",
}
OFFICIAL_SJC = "sjc.com.vn"
IGOLD = "igoldvn.com"
GOLD_API = "gold-api.com"
FRANKFURTER = "frankfurter.dev"
DOMESTIC_MAX_AGE = timedelta(hours=24)
SPOT_MAX_AGE = timedelta(minutes=30)
FX_MAX_DAYS = 3
Status = Literal["current", "stale", "unavailable"]


class DomesticQuote(BaseModel):
    product_id: UUID
    source: str
    business_date: date
    observed_at: datetime | None
    available_at: datetime
    buy_price: Decimal
    sell_price: Decimal


class ExternalQuote(BaseModel):
    series_code: str
    source: str
    business_date: date
    observed_at: datetime | None
    available_at: datetime
    value: Decimal


class DomesticSnapshot(BaseModel):
    status: Status
    quote: DomesticQuote | None


class ExternalSnapshot(BaseModel):
    status: Status
    quote: ExternalQuote | None


class MarketSnapshot(BaseModel):
    domestic: DomesticSnapshot
    spot: ExternalSnapshot
    fx: ExternalSnapshot
    world_vnd_per_luong: Decimal | None


def latest_domestic(db: Session, product_ids: list[UUID], now: datetime) -> dict[UUID, DomesticQuote]:
    if not product_ids:
        return {}
    query = (
        select(market_prices)
        .where(market_prices.c.product_id.in_(product_ids), market_prices.c.source == OFFICIAL_SJC,
               market_prices.c.observed_at.is_not(None), market_prices.c.available_at <= now)
        .distinct(market_prices.c.product_id)
        .order_by(market_prices.c.product_id, market_prices.c.observed_at.desc(), market_prices.c.id.desc())
    )
    return {row.product_id: DomesticQuote.model_validate(dict(row)) for row in db.execute(query).mappings()}


def domestic_status(quote: DomesticQuote | None, now: datetime) -> Status:
    if quote is None or quote.observed_at is None or quote.observed_at > now:
        return "unavailable"
    return "current" if now - quote.observed_at <= DOMESTIC_MAX_AGE else "stale"


def external_snapshot(db: Session, code: str, source: str, now: datetime) -> ExternalSnapshot:
    query = (
        select(external_prices)
        .where(external_prices.c.series_code == code, external_prices.c.source == source)
        .order_by(external_prices.c.business_date.desc(), external_prices.c.observed_at.desc().nulls_last(),
                  external_prices.c.id.desc()).limit(1)
    )
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        return ExternalSnapshot(status="unavailable", quote=None)
    quote = ExternalQuote.model_validate(dict(row))
    if code == "XAU_USD":
        current = quote.observed_at is not None and now - quote.observed_at <= SPOT_MAX_AGE
    else:
        current = (now.astimezone(VIETNAM).date() - quote.business_date).days <= FX_MAX_DAYS
    return ExternalSnapshot(status="current" if current else "stale", quote=quote)


@router.get("/latest")
def market_latest(db: DBSession, product_id: UUID) -> MarketSnapshot:
    if db.scalar(select(products.c.id).where(products.c.id == product_id)) is None:
        raise HTTPException(404, "Không tìm thấy sản phẩm.")
    now = datetime.now(timezone.utc)
    quote = latest_domestic(db, [product_id], now).get(product_id)
    spot = external_snapshot(db, "XAU_USD", GOLD_API, now)
    fx = external_snapshot(db, "USD_VND", FRANKFURTER, now)
    converted = None
    if spot.status == fx.status == "current" and spot.quote and fx.quote:
        converted = (
            spot.quote.value * fx.quote.value * Decimal("37.5") / Decimal("31.1034768")
        ).quantize(Decimal("0.01"))
    return MarketSnapshot(
        domestic=DomesticSnapshot(status=domestic_status(quote, now), quote=quote),
        spot=spot, fx=fx, world_vnd_per_luong=converted,
    )


@router.get("/history")
def market_history(
    db: DBSession, product_id: UUID, date_from: date | None = None, date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=366)] = 30,
) -> list[DomesticQuote]:
    if db.scalar(select(products.c.id).where(products.c.id == product_id)) is None:
        raise HTTPException(404, "Không tìm thấy sản phẩm.")
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Khoảng ngày không hợp lệ.")
    return domestic_history(db, product_id, date_from, date_to, limit)


def domestic_history(
    db: Session, product_id: UUID, date_from: date | None, date_to: date | None,
    limit: int, *, available_by: datetime | None = None,
) -> list[DomesticQuote]:
    query = select(market_prices).where(market_prices.c.product_id == product_id, market_prices.c.source == IGOLD)
    if date_from is not None:
        query = query.where(market_prices.c.business_date >= date_from)
    if date_to is not None:
        query = query.where(market_prices.c.business_date <= date_to)
    if available_by is not None:
        query = query.where(market_prices.c.available_at <= available_by)
        query = query.distinct(market_prices.c.business_date)
    query = query.order_by(market_prices.c.business_date.desc(), market_prices.c.id.desc()).limit(limit)
    return [DomesticQuote.model_validate(dict(row)) for row in db.execute(query).mappings()]
