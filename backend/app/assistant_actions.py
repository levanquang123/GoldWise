"""Preview and confirm account-scoped ledger changes from the portfolio assistant."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import jwt
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import DateTime, Uuid, column, delete, insert, select, table

from backend.app.auth import CurrentUser, frontend_origin, issuer, jwt_secret
from backend.app.config import get_setting
from backend.app.database import DBSession
from backend.app.tables import products, transactions
from backend.app.transactions import (
    Transaction, TransactionInput, create_transaction, delete_transaction, lock_ledger,
    money, owned_by, transaction_fields, update_transaction,
)

router = APIRouter()
receipts = table(
    "assistant_confirmations", column("user_id", Uuid), column("operation_id", Uuid),
    column("expires_at", DateTime(timezone=True)), schema="goldwise",
)
audience = "goldwise-assistant-confirmation"


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation: Literal["create", "update", "delete"]
    draft: TransactionInput | None = None
    expected: Transaction | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if (self.operation == "create") != (self.expected is None):
            raise ValueError("Cần cung cấp giao dịch gốc khi sửa hoặc hủy.")
        if (self.operation == "delete") != (self.draft is None):
            raise ValueError("Cần cung cấp bản nháp khi thêm hoặc sửa.")
        return self


class Confirmation(BaseModel):
    token: str
    review: str


class ConfirmInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: Annotated[str, Field(min_length=1, max_length=4096)]


def ollama_enabled() -> bool:
    return (get_setting("GOLDWISE_AI_MODE") == "ollama"
            and urlsplit(frontend_origin).hostname in {"127.0.0.1", "localhost", "::1"})


def hosted_portfolio_enabled() -> bool:
    return get_setting("GOLDWISE_AI_MODE") in {"portfolio", "groq"}


def require_portfolio() -> None:
    if not (hosted_portfolio_enabled() or ollama_enabled()):
        raise HTTPException(503, "Trợ lý GoldWise chưa được bật.")


def owned_transaction(db: DBSession, user_id: UUID, transaction_id: int) -> Transaction:
    row = db.execute(select(*transaction_fields).where(
        transactions.c.id == transaction_id, owned_by(user_id),
    )).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Không tìm thấy giao dịch.")
    return Transaction.model_validate(dict(row))


def check_expected(db: DBSession, user_id: UUID, expected: Transaction) -> None:
    if owned_transaction(db, user_id, expected.id) != expected:
        raise HTTPException(409, "Giao dịch đã thay đổi. Hãy mở lại bản nháp.")


def display_number(value: Decimal) -> str:

    integer, _, fraction = format(value, ",f").partition(".")
    fraction = fraction.rstrip("0")
    return integer.replace(",", ".") + ("," + fraction if fraction else "")


def cash(quantity: Decimal, unit_price: Decimal, fee: Decimal, kind: str) -> Decimal:
    with localcontext() as context:
        context.prec = 48
        return quantity * unit_price + (fee if kind == "BUY" else -fee)


def trade_review(db: DBSession, values: Transaction) -> str:
    name = db.scalar(select(products.c.name).where(products.c.id == values.product_id))
    if name is None:
        raise HTTPException(422, "Sản phẩm vàng không hợp lệ.")
    kind = "Mua" if values.type == "BUY" else "Bán"
    label = "tiền trả" if values.type == "BUY" else "tiền thu"
    with localcontext() as context:
        context.prec = 48
        total = money(cash(values.quantity_gram, values.unit_price, values.fee, values.type))
    day = values.transaction_date.strftime("%d/%m/%Y")
    return (
        f"{kind} {display_number(values.quantity_gram)} gram · {name} · {day}\n"
        f"Đơn giá {display_number(values.unit_price)} ₫/gram · Phí {display_number(values.fee)} ₫"
        f" · {label.capitalize()} {display_number(total)} ₫"
    )


@router.post("/preview")
def preview(action: Action, user_id: CurrentUser, db: DBSession, response: Response) -> Confirmation:
    require_portfolio()
    response.headers["Cache-Control"] = "no-store"
    original = ""
    if action.expected is not None:
        check_expected(db, user_id, action.expected)
        original = f"#{action.expected.id}\n" + trade_review(db, action.expected)
    if action.draft is None:
        review = "Hủy giao dịch " + original
    else:
        updated = Transaction.model_validate({"id": 0, **action.draft.storage_values()})
        review = trade_review(db, updated)
        if original:
            review = f"Giao dịch {original}\n\nSau khi sửa\n{review}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=15)
    token = jwt.encode({
        "iss": issuer, "aud": audience, "sub": str(user_id), "exp": int(expires.timestamp()),
        "jti": str(uuid4()), "action": action.model_dump(mode="json"),
    }, jwt_secret(), algorithm="HS256")
    return Confirmation(token=token, review=review)


@router.post("/confirm", status_code=204)
def confirm(body: ConfirmInput, user_id: CurrentUser, db: DBSession) -> Response:
    require_portfolio()
    try:
        claims = jwt.decode(body.token, jwt_secret(), algorithms=["HS256"], issuer=issuer,
                            audience=audience, subject=str(user_id),
                            options={"require": ["iss", "aud", "sub", "exp", "jti"]})
        action = Action.model_validate(claims["action"])
        operation_id = UUID(claims["jti"])
        expires_at = datetime.fromtimestamp(claims["exp"], timezone.utc)
    except (jwt.InvalidTokenError, ValidationError, ValueError, KeyError, TypeError):
        raise HTTPException(400, "Bản xác nhận không hợp lệ hoặc đã hết hạn. Hãy xem lại giao dịch.") from None

    lock_ledger(db, user_id)
    now = datetime.now(timezone.utc)
    if expires_at <= now:
        raise HTTPException(400, "Bản xác nhận đã hết hạn. Hãy xem lại giao dịch.")
    if db.scalar(select(receipts.c.operation_id).where(
        receipts.c.user_id == user_id, receipts.c.operation_id == operation_id,
    )) is not None:
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    if action.expected is not None:
        check_expected(db, user_id, action.expected)
    if action.draft is not None:
        values = action.draft.storage_values()
        identical = select(transactions.c.id).where(
            owned_by(user_id), *(transactions.c[name] == value for name, value in values.items()),
        )
        if action.expected is not None:
            identical = identical.where(transactions.c.id != action.expected.id)
        if db.scalar(identical.limit(1)) is not None:
            raise HTTPException(409, "Đã có giao dịch với cùng ngày, sản phẩm, loại, khối lượng, đơn giá và phí.")

    db.execute(delete(receipts).where(
        receipts.c.user_id == user_id, receipts.c.expires_at <= now,
    ))
    db.execute(insert(receipts).values(user_id=user_id, operation_id=operation_id, expires_at=expires_at))
    # The existing writer commits the receipt with its ledger change after replay.
    if action.operation == "create":
        create_transaction(action.draft, user_id, db)
    elif action.operation == "update":
        update_transaction(action.expected.id, action.draft, user_id, db)
    else:
        delete_transaction(action.expected.id, user_id, db)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
