"""Derive money from the user's explicit statements, without model guesses."""

import re
import unicodedata
from decimal import Decimal, InvalidOperation, localcontext


NUMBER = r"\d+(?:[.,]\d+)*"
AMOUNT = rf"(?P<amount>{NUMBER})(?:\s*(?P<scale>trieu|nghin|ngan|tr|k|vnd|dong|d|₫)(?!\w))?(?:\s*(?:dong|vnd|₫)(?!\w))?(?!\w|[.,]\d)"
UNIT = r"(?P<unit>chi|luong|gram|g)\b"
FEE = re.compile(r"\b(?:phi|tien cong)\s*[:=]?\s*" + AMOUNT)
NO_FEE = re.compile(r"\b(?:khong (?:mat |co )?phi|phi\s+(?:khong|mien))\b")
PER_UNIT = re.compile(r"(?<![\w.,+-])" + AMOUNT + r"\s*(?:/\s*|(?:mot|moi|tren)\s+)" + UNIT)
PER_UNIT_PREFIX = re.compile(r"\b(?:moi|tren)\s+" + UNIT + r"\s*(?:(?:la|gia)\s+)?[:=]?\s*" + AMOUNT)
UNIT_PRICE = re.compile(r"\bdon gia\s*[:=]?\s*(?:(?:la|thanh|sang|xuong|len|ve)\s+)?" + AMOUNT)
TOTAL_PRICE = re.compile(r"\btong(?:\s+(?:tien|so tien|cong))?\s*[:=]?\s*" + AMOUNT)
AMBIGUOUS = re.compile(r"(?<!don )\bgia\s*[:=]?\s*" + AMOUNT)
BARE_AMOUNT = re.compile(r"^\s*" + AMOUNT + r"\s*[.!]?\s*$")
QUANTITY = re.compile(r"(?<![\w.,/+-])(" + NUMBER + r")\s*" + UNIT)
CORRECTION = re.compile(r"\b(sua|doi|dinh chinh|nham|bo)\b")


def normalized(message: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", message.casefold())
                   if not unicodedata.combining(ch)).replace("đ", "d").replace("−", "-")


def trade_directions(message: str) -> set[str]:
    # The Vietnamese pronoun "bạn" becomes "ban" after accent removal.
    text = re.sub(r"\bbạn\b", "", unicodedata.normalize("NFC", message), flags=re.IGNORECASE)
    return set(re.findall(r"\b(mua|ban(?!\s+(?:oi|giup|ghi|co the)\b))\b", normalized(text)))


def amount(match: re.Match) -> Decimal | None:
    raw = match["amount"]
    factor = {"trieu": 1_000_000, "tr": 1_000_000, "nghin": 1000, "ngan": 1000, "k": 1000}.get(match["scale"], 1)
    if len(raw) > 22 or (factor != 1 and re.fullmatch(r"\d{1,3}\.\d{3}", raw)):
        return None
    if factor == 1 and re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,6})?", raw):
        raw = raw.replace(".", "")
    elif factor == 1 and re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,6})?", raw):
        raw = raw.replace(",", "")
    raw = raw.replace(",", ".")
    if not re.fullmatch(r"\d+(?:\.\d{1,6})?", raw):
        return None
    return Decimal(raw) * factor


def canonical_unit(unit: str) -> str:
    return "gram" if unit == "g" else unit


def confirmed_amounts(messages: list[str], quantity: str | None, unit: str | None) -> tuple[str | None, str | None]:
    price = pending = fee = None
    price_unit = last_unit = None
    is_total = False
    last_size = None

    for message in messages:
        content = normalized(message)
        if "?" in content:
            continue
        sizes = list(QUANTITY.finditer(content))
        if len(sizes) == 1:
            size = (Decimal(sizes[0][1].replace(",", ".")) if re.fullmatch(r"\d+(?:[.,]\d+)?", sizes[0][1])
                    else None, canonical_unit(sizes[0]["unit"]))
            if last_size and size != last_size and (is_total or size[1] != last_unit):
                price = pending = None
            last_size, last_unit = size, size[1]

        fees = list(FEE.finditer(content))
        free = bool(NO_FEE.search(content))
        if re.search(r"\b(phi|tien cong)\b", content):
            fee = Decimal(0) if free and not fees else amount(fees[0]) if len(fees) == 1 and not free else None
        price_text = FEE.sub("", content)
        direct = [*PER_UNIT.finditer(price_text), *PER_UNIT_PREFIX.finditer(price_text)]
        labelled = list(UNIT_PRICE.finditer(price_text))
        totals = list(TOTAL_PRICE.finditer(price_text))
        ambiguous = list(AMBIGUOUS.finditer(price_text))
        bare = BARE_AMOUNT.fullmatch(price_text)
        if bare and bare["scale"]:
            ambiguous.append(bare)
        if direct or labelled or totals:
            price, pending, price_unit, is_total = None, None, None, False
            if len(direct) == 1 and not totals and (not labelled or (
                len(labelled) == 1 and amount(labelled[0]) == amount(direct[0])
            )):
                price, price_unit = amount(direct[0]), canonical_unit(direct[0]["unit"])
            elif not direct and len(labelled) == 1 and not totals:
                price, price_unit = amount(labelled[0]), last_unit or unit
            elif not direct and not labelled and len(totals) == 1 and not re.search(
                r"\b(gom|ca|sau|da tinh|bao gom)\s+phi\b", content,
            ):
                price, price_unit, is_total = amount(totals[0]), last_unit or unit, True
        elif ambiguous:
            price, pending = None, amount(ambiguous[0]) if len(ambiguous) == 1 else None
        elif pending is not None and re.search(r"\b(la|do la)\s+(tong(?: tien)?|don gia)\b", content):
            price, price_unit, is_total = pending, last_unit or unit, bool(re.search(r"\btong\b", content))
            pending = None
        elif CORRECTION.search(content) and re.search(r"\b(gia|tong)\b", price_text):
            price = pending = None

    if price is not None and is_total:
        try:
            qty = Decimal(quantity or "")
            with localcontext() as context:
                context.prec = 50
                per_unit = (price / qty).quantize(Decimal("0.000001")) if qty.is_finite() and qty > 0 else None
                price = per_unit if per_unit is not None and per_unit * qty == price else None
        except InvalidOperation:
            price = None
    if price_unit != unit or (price is not None and price <= 0):
        price = None
    return (format(price.normalize(), "f") if price is not None else None,
            format(fee.normalize(), "f") if fee is not None else None)
