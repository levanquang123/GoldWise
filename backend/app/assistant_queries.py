"""Answer common Vietnamese account questions from the authenticated ledger."""

import re
from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Literal
from uuid import UUID

from sqlalchemy import Date, DateTime, case, cast, func, select
from sqlalchemy.orm import Session

from backend.app.assistant_actions import cash, display_number
from backend.app.tables import products, transactions
from backend.app.trade_chat_amounts import normalized
from backend.app.transactions import list_transactions, money, owned_by, portfolio_summary, positions

Intent = Literal["portfolio", "profit", "history", "statistics"]
HISTORY = re.compile(r"\b(lich su|danh sach|liet ke|giao dich gan (?:nhat|day)|giao dich nao|da (?:mua|ban) (?:gi|nhung gi))\b")
STATISTICS = re.compile(
    r"\b(thong ke|bao nhieu giao dich|bao nhieu lan|tong (?:tien|so tien) (?:mua|ban)|"
    r"(?:da )?(?:mua|ban) bao nhieu|bao nhieu vang da (?:mua|ban)|theo (?:ngay|tuan|thang|nam))\b"
)
PORTFOLIO = re.compile(r"\b(danh muc|tai san|nam giu|gia von|loi nhuan|lai lo|lai bao nhieu|dang (?:co|giu|so huu)|so huu|gia tri|con bao nhieu|so du|bao nhieu vang)\b")
FOLLOW_UP = re.compile(r"^(?:con|the con|vay con|neu la|tinh theo|chi xem|chi tinh)\b")
PERIOD = re.compile(r"\b(hom nay|hom qua|(?:tuan|thang|nam) (?:nay|truoc))\b")
DAY = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b")
MONTH = re.compile(r"\bthang (\d{1,2})[/-](\d{4})\b")
DIRECTION = re.compile(r"\b(mua|ban)\b")


def explicit_intent(message: str) -> Intent | None:
    if STATISTICS.search(message):
        return "statistics"
    if HISTORY.search(message):
        return "history"
    if PORTFOLIO.search(message):
        return "portfolio"
    return None


def read_request(messages: list[str]) -> tuple[Intent, list[str]] | None:
    filters = []
    for raw in reversed(messages):
        message = normalized(raw).rstrip("?.! ")
        filters.append(message)
        if intent := explicit_intent(message):
            return intent, filters
        if not (FOLLOW_UP.match(message) or PERIOD.fullmatch(message)
                or re.fullmatch(r"(?:chi )?(?:mua|ban)", message)):
            break
    return None


def next_month(day: date) -> date:
    return date(day.year + (day.month == 12), day.month % 12 + 1, 1)


def date_bounds(message: str, today: date) -> tuple[date | None, date | None]:
    dates = DAY.findall(message)
    if dates:
        if len(dates) > 2:
            raise ValueError("Hãy nhập một ngày hoặc khoảng gồm hai ngày.")
        parsed = [
            date.fromisoformat(value) if "-" in value else date(*map(int, reversed(value.split("/"))))
            for value in dates
        ]
        if parsed[0] > parsed[-1]:
            raise ValueError("Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
        return parsed[0], parsed[-1]
    if month := MONTH.search(message):
        start = date(int(month[2]), int(month[1]), 1)
        return start, next_month(start) - timedelta(days=1)
    period = PERIOD.search(message)
    if period is None:
        if re.search(r"\b(?:\d+\s+(?:ngay|tuan|thang|nam)|(?:ngay|tuan|thang|nam)\s+\d|gan day)\b", message):
            # "lịch sử giao dịch gần đây" uses the latest history page.
            if not re.search(r"\bgiao dich gan day\b", message):
                raise ValueError("Hãy dùng ngày đầy đủ, một khoảng ngày hoặc mốc như tháng này.")
        return None, None
    match period[0]:
        case "hom nay":
            return today, today
        case "hom qua":
            yesterday = today - timedelta(days=1)
            return yesterday, yesterday
    unit, part = period[0].split()
    if unit == "tuan":
        current = today - timedelta(days=today.weekday())
        start = current - timedelta(days=7) if part == "truoc" else current
        return start, start + timedelta(days=6)
    if unit == "thang":
        current = today.replace(day=1)
        start = (current - timedelta(days=1)).replace(day=1) if part == "truoc" else current
        return start, next_month(start) - timedelta(days=1)
    year = today.year - (part == "truoc")
    return date(year, 1, 1), date(year, 12, 31)


def direction(message: str) -> Literal["BUY", "SELL"] | None:
    words = set(DIRECTION.findall(message))
    if words == {"mua"}:
        return "BUY"
    if words == {"ban"}:
        return "SELL"
    return None


def vnd(value: Decimal | None) -> str:
    if value is None:
        return "chưa có báo giá mua vào đủ mới"
    with localcontext() as context:
        context.prec = 48
        return f"{display_number(money(value))} ₫"


def realized_in_period(db: Session, user_id: UUID, period: str, today: date) -> str:
    start, end = date_bounds(period, today)
    if start is None or end is None:
        return "Bạn muốn xem lãi/lỗ đã thực hiện trong kỳ nào?"
    with localcontext() as context:
        context.prec = 48
        before = sum((p.realized for p in positions(db, user_id, through=start - timedelta(days=1)).values()), Decimal(0))
        after = sum((p.realized for p in positions(db, user_id, through=min(end, today)).values()), Decimal(0))
        return (f"Từ {start:%d/%m/%Y} đến {min(end, today):%d/%m/%Y}, "
                f"lãi/lỗ đã thực hiện từ giao dịch bán là **{vnd(after - before)}**. "
                "Con số này chưa tính biến động giá của vàng bạn vẫn giữ.")


def answer_query(db: Session, user_id: UUID, request: tuple[Intent, list[str]], today: date) -> str:
    intent, filters = request
    if intent == "profit":
        value = portfolio_summary(db, user_id)
        return (f"Lãi/lỗ hiện tại: **{vnd(value.total_pl)}**.\n"
                f"- Đã thực hiện: {vnd(value.realized_pl)}\n"
                f"- Chưa thực hiện: {vnd(value.unrealized_pl)}")
    if intent == "portfolio":
        if any(PERIOD.search(message.replace("hom nay", "")) or DAY.search(message) or MONTH.search(message)
               for message in filters):
            return ("Tôi có thể tính giá vốn, giá trị danh mục và lãi/lỗ hiện tại. "
                    "Để xem số liệu mua bán của một kỳ, hãy hỏi thống kê giao dịch trong kỳ đó.")
        value = portfolio_summary(db, user_id)
        grams = sum((row.quantity_gram for row in value.holdings), Decimal(0))
        return "\n".join((
            f"Vàng đang sở hữu: {display_number(grams)} gram.",
            f"Tổng giá vốn còn lại: {vnd(value.cost)}.",
            f"Giá trị danh mục: {vnd(value.market_value)}.",
            f"Lãi/lỗ đã thực hiện: {vnd(value.realized_pl)}.",
            f"Lãi/lỗ chưa thực hiện: {vnd(value.unrealized_pl)}.",
            f"Tổng lãi/lỗ: {vnd(value.total_pl)}.",
        ))
    try:
        start, end = None, None
        for message in filters:
            start, end = date_bounds(message, today)
            if start is not None:
                break
    except (ValueError, OverflowError):
        return "Hãy nhập khoảng thời gian hợp lệ, ví dụ tháng này hoặc từ 01/11/2026 đến 30/11/2026."
    trade_type = next((direction(message) for message in filters if DIRECTION.search(message)), None)
    label = f"{start:%d/%m/%Y} đến {end:%d/%m/%Y}" if start and end else "toàn bộ lịch sử"
    label += {"BUY": " · chỉ mua", "SELL": " · chỉ bán", None: ""}[trade_type]
    if intent == "history":
        rows = list_transactions(user_id, db, type=trade_type, date_from=start, date_to=end, limit=11)
        if not rows:
            return f"Không có giao dịch ({label})."
        lines = [f"Lịch sử giao dịch ({label})."]
        names = dict(db.execute(select(products.c.id, products.c.name).where(
            products.c.id.in_({row.product_id for row in rows[:10]}),
        )).tuples().all())
        for row in rows[:10]:
            kind = "Mua" if row.type == "BUY" else "Bán"
            total = cash(row.quantity_gram, row.unit_price, row.fee, row.type)
            lines.append(f"#{row.id} · {row.transaction_date:%d/%m/%Y} · {kind} "
                         f"{display_number(row.quantity_gram)} gram · {names[row.product_id]} · {vnd(total)} gồm phí.")
        if len(rows) > 10:
            lines.append("Đang hiển thị 10 giao dịch gần nhất. Hãy thu hẹp khoảng ngày để xem thêm.")
        return "\n".join(lines)

    day = transactions.c.transaction_date
    grouping_units = {"ngay": "day", "tuan": "week", "thang": "month", "nam": "year"}
    granularity = next((match[1] for message in filters
                        if (match := re.search(r"\btheo (ngay|tuan|thang|nam)\b", message))), "thang")
    grouping = grouping_units[granularity]
    bucket = cast(func.date_trunc(grouping, cast(day, DateTime)), Date)
    purchase = transactions.c.type == "BUY"
    quantity, fee = transactions.c.quantity_gram, transactions.c.fee
    gross = quantity * transactions.c.unit_price
    statement = select(
        bucket.label("period"),
        func.count().filter(purchase).label("purchases"),
        func.count().filter(~purchase).label("sales"),
        func.sum(case((purchase, quantity), else_=0)).label("bought"),
        func.sum(case((~purchase, quantity), else_=0)).label("sold"),
        func.sum(case((purchase, gross + fee), else_=0)).label("spent"),
        func.sum(case((~purchase, gross - fee), else_=0)).label("received"),
    ).where(owned_by(user_id)).group_by(bucket).order_by(bucket.desc()).limit(13)
    if trade_type:
        statement = statement.where(transactions.c.type == trade_type)
    if start and end:
        statement = statement.where(day.between(start, end))
    rows = db.execute(statement).mappings().all()
    heading = {"day": "theo ngày", "week": "theo tuần, ghi ngày bắt đầu", "month": "theo tháng", "year": "theo năm"}
    if not rows:
        return f"Không có giao dịch để thống kê ({label})."
    lines = [f"Thống kê {heading[grouping]} ({label})."]
    pattern = {"day": "%d/%m/%Y", "week": "%d/%m/%Y", "month": "%m/%Y", "year": "%Y"}[grouping]
    for row in rows[:12]:
        lines.append(f"{row.period:{pattern}} · Mua {row.purchases} lần / {display_number(row.bought)} gram / "
                     f"trả {vnd(row.spent)} · Bán {row.sales} lần / {display_number(row.sold)} gram / "
                     f"thu {vnd(row.received)}.")
    if len(rows) > 12:
        lines.append("Đang hiển thị 12 kỳ gần nhất có giao dịch.")
    return "\n".join(lines)
