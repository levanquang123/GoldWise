from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from os import getenv
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth import CurrentUser
from backend.app.database import DBSession
from backend.app.ledger import GRAMS_PER_UNIT
from backend.app.market import SJC_PRODUCT, VIETNAM, domestic_status, latest_domestic
from backend.app.tables import market_prices, ml_models, predictions, products, shadow_forecasts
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
    base_sell_price: Decimal
    predicted_price: Decimal
    predicted_sell_price: Decimal | None
    publication_date: date | None
    issued_at: datetime
    target_date: date
    target_at: datetime
    actual_price: Decimal | None
    actual_sell_price: Decimal | None
    absolute_error: Decimal | None
    absolute_sell_error: Decimal | None
    status: Literal["active", "awaiting_actual", "settled"]


class Impact(BaseModel):
    status: Literal["ready", "no_forecast", "no_holding", "no_quote", "stale_quote"]
    forecast: Forecast | None = None
    quantity_gram: Decimal | None = None
    current_buy: Decimal | None = None
    current_quote_observed_at: datetime | None = None
    value_change: Decimal | None = None


class ShadowForecast(BaseModel):
    policy: str
    target_date: date
    base_date: date
    issued_at: datetime
    naive_price: Decimal
    candidate_price: Decimal


class ForecastDay(BaseModel):
    target_date: date
    forecast: Forecast | None


def history(db: Session, now: datetime, limit: int, *, active_only: bool = False,
            primary_only: bool = False, latest_for_days: tuple[date, ...] = (),
            through: date | None = None, published_on: date | None = None,
            before_target_close: bool = False) -> list[Forecast]:
    base = market_prices.alias("forecast_base")
    actual = market_prices.alias("forecast_actual")
    query = (
        select(predictions, ml_models.c.model_name, ml_models.c.version,
               base.c.source, base.c.business_date.label("base_date"), base.c.buy_price.label("base_price"),
               base.c.sell_price.label("base_sell_price"), actual.c.buy_price.label("actual_price"),
               actual.c.sell_price.label("actual_sell_price"))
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
    if latest_for_days:
        query = query.where(predictions.c.target_date.in_(latest_for_days)).distinct(predictions.c.target_date)
    if through is not None:
        query = query.where(predictions.c.target_date <= through)
    if published_on is not None:
        query = query.where(predictions.c.publication_date == published_on)
    if before_target_close:
        query = query.where(predictions.c.issued_at < predictions.c.target_at)
    return [
        Forecast.model_validate({
            **row,
            "absolute_error": abs(row.predicted_price - row.actual_price) if row.actual_price is not None else None,
            "absolute_sell_error": abs(row.predicted_sell_price - row.actual_sell_price)
            if row.predicted_sell_price is not None and row.actual_sell_price is not None else None,
            "status": "settled" if row.actual_price is not None else
            "active" if row.target_at > now else "awaiting_actual",
        })
        for row in db.execute(query).mappings()
    ]


def forecasts_for_days(db: Session, now: datetime, days: tuple[date, ...]) -> list[ForecastDay]:
    rows = history(db, now, len(days), primary_only=True, latest_for_days=days)
    by_day = {row.target_date: row for row in rows}
    return [ForecastDay(target_date=day, forecast=by_day.get(day)) for day in days]


def upcoming_forecasts(db: Session, now: datetime) -> list[ForecastDay]:
    today = now.astimezone(VIETNAM).date()
    return forecasts_for_days(db, now, (today, today + timedelta(days=1)))


@router.get("/forecasts/upcoming")
def forecast_upcoming(db: DBSession) -> list[ForecastDay]:
    return upcoming_forecasts(db, datetime.now(timezone.utc))


@router.get("/forecasts/latest")
def latest_forecast(db: DBSession) -> Forecast | None:
    now = datetime.now(timezone.utc)
    rows = history(db, now, 1, primary_only=True, through=now.astimezone(VIETNAM).date())
    return rows[0] if rows else None


@router.get("/forecasts/history")
def forecast_history(db: DBSession, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[Forecast]:
    now = datetime.now(timezone.utc)
    return history(db, now, limit, through=now.astimezone(VIETNAM).date() + timedelta(days=1))


@router.get("/forecasts/shadow", include_in_schema=False)
def forecast_shadow(user_id: CurrentUser, db: DBSession, response: Response) -> list[ShadowForecast]:
    try:
        owner_id = UUID(getenv("FORECAST_SHADOW_OWNER_ID", ""))
    except ValueError:
        owner_id = None
    if user_id != owner_id:
        raise HTTPException(404, "Không tìm thấy.", headers={"Cache-Control": "private, no-store"})
    response.headers["Cache-Control"] = "private, no-store"
    trial = shadow_forecasts.c
    query = (select(trial.policy, trial.target_date, market_prices.c.business_date.label("base_date"),
                    trial.issued_at, trial.naive_price, trial.candidate_price)
             .select_from(shadow_forecasts.join(market_prices, trial.base_price_id == market_prices.c.id))
             .where(trial.issued_at <= datetime.now(timezone.utc))
             .order_by(trial.target_date.desc(), trial.issued_at.desc()).limit(10))
    return [ShadowForecast.model_validate(row) for row in db.execute(query).mappings()]


@router.get("/portfolio/forecast-impact")
def forecast_impact(user_id: CurrentUser, db: DBSession) -> Impact:
    now = datetime.now(timezone.utc)
    rows = history(db, now, 1, active_only=True, primary_only=True, latest_for_days=(now.astimezone(VIETNAM).date(),))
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
