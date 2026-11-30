from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth import CurrentUser
from backend.app.database import DBSession
from backend.app.ledger import GRAMS_PER_UNIT
from backend.app.market import SJC_PRODUCT, domestic_status, latest_domestic
from backend.app.tables import market_prices, ml_models, predictions, products
from backend.app.transactions import money, positions

router = APIRouter(tags=["Dự báo"])
NAIVE = "naive"


class Forecast(BaseModel):
    id: int
    product_id: UUID
    model_name: str
    version: str
    source: str
    base_date: date
    base_price: Decimal
    predicted_price: Decimal
    issued_at: datetime
    target_date: date
    target_at: datetime
    actual_price: Decimal | None
    absolute_error: Decimal | None
    status: Literal["active", "awaiting_actual", "settled"]


class Impact(BaseModel):
    status: Literal["ready", "no_forecast", "no_holding", "no_quote", "stale_quote"]
    forecast: Forecast | None = None
    quantity_gram: Decimal | None = None
    current_buy: Decimal | None = None
    current_quote_observed_at: datetime | None = None
    value_change: Decimal | None = None


def history(db: Session, now: datetime, limit: int, *, active_only: bool = False,
            primary_only: bool = False) -> list[Forecast]:
    base = market_prices.alias("forecast_base")
    actual = market_prices.alias("forecast_actual")
    query = (
        select(predictions, ml_models.c.model_name, ml_models.c.version,
               base.c.source, base.c.business_date.label("base_date"), base.c.buy_price.label("base_price"),
               actual.c.buy_price.label("actual_price"))
        .select_from(predictions)
        .join(ml_models, predictions.c.model_id == ml_models.c.id)
        .join(base, predictions.c.base_price_id == base.c.id)
        .join(products, predictions.c.product_id == products.c.id)
        .outerjoin(actual, predictions.c.actual_price_id == actual.c.id)
        .where(predictions.c.issued_at <= now, *(products.c[key] == value for key, value in SJC_PRODUCT.items()))
        .order_by(predictions.c.target_date.desc(), predictions.c.issued_at.desc(), predictions.c.id.desc())
        .limit(limit)
    )
    if active_only:
        query = query.where(predictions.c.target_at > now)
    if primary_only:
        query = query.where(ml_models.c.feature_config["selected"].as_boolean().is_(True))
    return [
        Forecast.model_validate({
            **row,
            "absolute_error": abs(row.predicted_price - row.actual_price) if row.actual_price is not None else None,
            "status": "settled" if row.actual_price is not None else
            "active" if row.target_at > now else "awaiting_actual",
        })
        for row in db.execute(query).mappings()
    ]


@router.get("/forecasts/latest")
def latest_forecast(db: DBSession) -> Forecast | None:
    rows = history(db, datetime.now(timezone.utc), 1, primary_only=True)
    return rows[0] if rows else None


@router.get("/forecasts/history")
def forecast_history(db: DBSession, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[Forecast]:
    return history(db, datetime.now(timezone.utc), limit)


@router.get("/portfolio/forecast-impact")
def forecast_impact(user_id: CurrentUser, db: DBSession) -> Impact:
    now = datetime.now(timezone.utc)
    rows = history(db, now, 1, active_only=True, primary_only=True)
    if not rows:
        return Impact(status="no_forecast")
    forecast = rows[0]
    position = positions(db, user_id).get(forecast.product_id)
    if not position or position.quantity <= 0:
        return Impact(status="no_holding", forecast=forecast)
    quote = latest_domestic(db, [forecast.product_id], now).get(forecast.product_id)
    freshness = domestic_status(quote, now)
    if quote is None or freshness != "current":
        return Impact(status="stale_quote" if freshness == "stale" else "no_quote",
                      forecast=forecast, quantity_gram=position.quantity)
    change = position.quantity / GRAMS_PER_UNIT["luong"] * (forecast.predicted_price - quote.buy_price)
    return Impact(status="ready", forecast=forecast, quantity_gram=position.quantity, current_buy=quote.buy_price,
                  current_quote_observed_at=quote.observed_at, value_change=money(change))
