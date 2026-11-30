from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, insert, select, update
from sqlalchemy.orm import Session

from backend.app.auth import CurrentUser
from backend.app.database import DBSession
from backend.app.ledger import GRAMS_PER_UNIT, OversellError, Position, replay
from backend.app.market import Status, domestic_status, latest_domestic
from backend.app.tables import products, transactions, users

router = APIRouter()
TransactionType = Literal["BUY", "SELL"]
Unit = Literal["gram", "chi", "luong"]
PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=20, decimal_places=6)]
Fee = Annotated[Decimal, Field(ge=0, max_digits=20, decimal_places=2)]
storage_scale = Decimal("0.000001")
money_scale = Decimal("0.01")
vietnam = ZoneInfo("Asia/Ho_Chi_Minh")
transaction_fields = tuple(column for column in transactions.c if column.name != "user_id")


class Product(BaseModel):
    id: UUID
    name: str
    brand: str
    gold_type: str
    region: str


class TransactionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    type: TransactionType
    quantity: PositiveAmount
    unit: Unit
    unit_price: PositiveAmount
    fee: Fee = Decimal(0)
    transaction_date: date

    @model_validator(mode="after")
    def validate_storage(self):
        if self.transaction_date > datetime.now(vietnam).date():
            raise ValueError("Ngày giao dịch không được ở tương lai.")
        quantity = self.quantity * GRAMS_PER_UNIT[self.unit]
        if quantity >= Decimal(10) ** 14 or quantity != quantity.quantize(storage_scale):
            raise ValueError("Khối lượng quy đổi phải vừa phạm vi lưu trữ và tối đa 6 chữ số thập phân theo gram.")
        if (self.unit_price / GRAMS_PER_UNIT[self.unit]).quantize(storage_scale, rounding=ROUND_HALF_UP) <= 0:
            raise ValueError("Đơn giá quy đổi phải lớn hơn 0.")
        return self

    def storage_values(self) -> dict:
        grams = GRAMS_PER_UNIT[self.unit]
        return {
            "product_id": self.product_id,
            "type": self.type,
            "quantity_gram": self.quantity * grams,
            "unit_price": (self.unit_price / grams).quantize(storage_scale, rounding=ROUND_HALF_UP),
            "fee": self.fee,
            "transaction_date": self.transaction_date,
        }


class Transaction(BaseModel):
    id: int
    product_id: UUID
    type: TransactionType
    quantity_gram: Decimal
    unit_price: Decimal
    fee: Decimal
    transaction_date: date


class Holding(BaseModel):
    product_id: UUID
    quantity_gram: Decimal
    cost: Decimal
    average_cost_per_gram: Decimal
    market_value: Decimal | None
    market_status: Status
    quote_observed_at: datetime | None


class Portfolio(BaseModel):
    cost: Decimal
    realized_pl: Decimal
    market_value: Decimal | None
    unrealized_pl: Decimal | None
    total_pl: Decimal | None
    holdings: list[Holding]


@router.get("/market/products", tags=["Danh mục sản phẩm"])
def list_products(db: DBSession) -> list[Product]:
    return [Product.model_validate(dict(row)) for row in db.execute(
        select(products).order_by(products.c.name, products.c.region, products.c.id),
    ).mappings()]


def owned_by(user_id: UUID):
    return transactions.c.user_id == user_id


def positions(db: Session, user_id: UUID, *, through: date | None = None) -> dict[UUID, Position]:
    statement = select(*transaction_fields).where(owned_by(user_id))
    if through is not None:
        statement = statement.where(transactions.c.transaction_date <= through)
    rows = db.execute(statement.order_by(transactions.c.transaction_date, transactions.c.id))
    return replay(rows)


def lock_ledger(db: Session, user_id: UUID) -> None:
    # All writers lock the owner before changing rows, including product changes.
    locked = db.scalar(select(users.c.id).where(users.c.id == user_id).with_for_update())
    if locked is None:
        raise HTTPException(401, "Phiên truy cập không hợp lệ.")


def check_product(db: Session, product_id: UUID) -> None:
    if db.scalar(select(products.c.id).where(products.c.id == product_id)) is None:
        raise HTTPException(422, "Sản phẩm vàng không hợp lệ.")


def commit_ledger(db: Session, user_id: UUID) -> None:
    try:
        positions(db, user_id)
    except OversellError:
        db.rollback()
        raise HTTPException(409, "Giao dịch khiến số dư vàng bị âm tại một thời điểm trong lịch sử.") from None
    db.commit()


@router.get("/transactions", tags=["Giao dịch"])
def list_transactions(
    user_id: CurrentUser,
    db: DBSession,
    product_id: UUID | None = None,
    type: TransactionType | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Transaction]:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Khoảng ngày không hợp lệ.")
    statement = select(*transaction_fields).where(owned_by(user_id))
    if product_id is not None:
        statement = statement.where(transactions.c.product_id == product_id)
    if type is not None:
        statement = statement.where(transactions.c.type == type)
    if date_from is not None:
        statement = statement.where(transactions.c.transaction_date >= date_from)
    if date_to is not None:
        statement = statement.where(transactions.c.transaction_date <= date_to)
    statement = statement.order_by(
        transactions.c.transaction_date.desc(), transactions.c.id.desc(),
    ).offset(offset).limit(limit)
    return [Transaction.model_validate(dict(row)) for row in db.execute(statement).mappings()]


@router.post("/transactions", status_code=201, tags=["Giao dịch"])
def create_transaction(body: TransactionInput, user_id: CurrentUser, db: DBSession) -> Transaction:
    lock_ledger(db, user_id)
    check_product(db, body.product_id)
    command = insert(transactions).values(user_id=user_id, **body.storage_values())
    row = db.execute(command.returning(*transaction_fields)).mappings().one()
    commit_ledger(db, user_id)
    return Transaction.model_validate(dict(row))


@router.put("/transactions/{transaction_id}", tags=["Giao dịch"])
def update_transaction(transaction_id: int, body: TransactionInput, user_id: CurrentUser, db: DBSession) -> Transaction:
    lock_ledger(db, user_id)
    command = update(transactions).where(transactions.c.id == transaction_id, owned_by(user_id))
    if db.scalar(select(transactions.c.id).where(transactions.c.id == transaction_id, owned_by(user_id))) is None:
        raise HTTPException(404, "Không tìm thấy giao dịch.")
    check_product(db, body.product_id)
    row = db.execute(command.values(**body.storage_values()).returning(*transaction_fields)).mappings().one()
    commit_ledger(db, user_id)
    return Transaction.model_validate(dict(row))


@router.delete("/transactions/{transaction_id}", status_code=204, tags=["Giao dịch"])
def delete_transaction(transaction_id: int, user_id: CurrentUser, db: DBSession) -> Response:
    lock_ledger(db, user_id)
    command = delete(transactions).where(transactions.c.id == transaction_id, owned_by(user_id))
    if db.scalar(command.returning(transactions.c.id)) is None:
        raise HTTPException(404, "Không tìm thấy giao dịch.")
    commit_ledger(db, user_id)
    return Response(status_code=204)


def money(value: Decimal) -> Decimal:
    return value.quantize(money_scale, rounding=ROUND_HALF_UP)


def portfolio_summary(db: Session, user_id: UUID) -> Portfolio:
    positions_by_product = positions(db, user_id)
    open_positions = [(product_id, position) for product_id, position in positions_by_product.items()
                      if position.quantity > 0]
    now = datetime.now(timezone.utc)
    quotes = latest_domestic(db, [product_id for product_id, _ in open_positions], now)
    holdings = []
    unrounded_value = Decimal(0)
    all_valued = True
    with localcontext() as context:
        context.prec = 48
        for product_id, position in open_positions:
            quote = quotes.get(product_id)
            status = domestic_status(quote, now)
            market_value = None
            if status == "current" and quote is not None:
                value = position.quantity * quote.buy_price / GRAMS_PER_UNIT["luong"]
                unrounded_value += value
                market_value = money(value)
            else:
                all_valued = False
            holdings.append(Holding(
                product_id=product_id, quantity_gram=position.quantity, cost=money(position.cost),
                average_cost_per_gram=money(position.cost / position.quantity), market_value=market_value,
                market_status=status, quote_observed_at=quote.observed_at if quote else None,
            ))
        cost = sum((position.cost for position in positions_by_product.values()), Decimal(0))
        realized = sum((position.realized for position in positions_by_product.values()), Decimal(0))
        unrealized = unrounded_value - cost
        return Portfolio(
            cost=money(cost), realized_pl=money(realized), holdings=holdings,
            market_value=money(unrounded_value) if all_valued else None,
            unrealized_pl=money(unrealized) if all_valued else None,
            total_pl=money(realized + unrealized) if all_valued else None,
        )


@router.get("/portfolio", tags=["Tài sản"])
def portfolio(user_id: CurrentUser, db: DBSession) -> Portfolio:
    return portfolio_summary(db, user_id)


@router.get("/portfolio/holdings", tags=["Tài sản"])
def holdings(user_id: CurrentUser, db: DBSession) -> list[Holding]:
    return portfolio_summary(db, user_id).holdings
