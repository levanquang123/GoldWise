from dataclasses import dataclass
from decimal import Decimal, localcontext
from typing import Iterable, Protocol
from uuid import UUID

ZERO = Decimal(0)
GRAMS_PER_UNIT = {"gram": Decimal(1), "chi": Decimal("3.75"), "luong": Decimal("37.5")}


class LedgerEntry(Protocol):
    product_id: UUID
    type: str
    quantity_gram: Decimal
    unit_price: Decimal
    fee: Decimal


class OversellError(ValueError):
    pass


@dataclass
class Position:
    quantity: Decimal = ZERO
    cost: Decimal = ZERO
    realized: Decimal = ZERO


def replay(entries: Iterable[LedgerEntry]) -> dict[UUID, Position]:
    positions: dict[UUID, Position] = {}
    with localcontext() as context:
        context.prec = 48
        for entry in entries:
            position = positions.setdefault(entry.product_id, Position())
            quantity = entry.quantity_gram
            gross = quantity * entry.unit_price
            if entry.type == "BUY":
                position.quantity += quantity
                position.cost += gross + entry.fee
                continue

            if quantity > position.quantity:
                raise OversellError
            sold_cost = position.cost if quantity == position.quantity else position.cost * quantity / position.quantity
            position.quantity -= quantity
            position.cost -= sold_cost
            position.realized += gross - entry.fee - sold_cost
    return positions
