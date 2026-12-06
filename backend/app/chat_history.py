"""Account-scoped conversation storage. Only plain text is persisted."""

import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import text

from backend.app.assistant_dialogue import market_context, market_follow_up, market_request
from backend.app.assistant_queries import FOLLOW_UP, PERIOD, explicit_intent
from backend.app.auth import CurrentUser
from backend.app.chat_privacy import REMOVED, contains_private_text
from backend.app.database import DBSession
from backend.app.trade_chat_amounts import normalized

router = APIRouter(prefix="/trade-assistant/history", tags=["Lịch sử GoldWise AI"])
DEFAULT_TITLE = "Cuộc trò chuyện mới"
MAX_CONVERSATIONS = 50
MAX_TURNS = 100
PRIVATE = {"Cache-Control": "private, no-store"}


class Rename(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


def safe_text(value: str, name: str | None) -> str:
    name = normalized(name).strip() if isinstance(name, str) else ""
    if contains_private_text(value) or (len(name) >= 2 and re.search(
        rf"(?<!\w){re.escape(name)}(?!\w)", normalized(value)
    )):
        return REMOVED
    return value.replace("\x00", "")


def full_name(db, user_id):
    return db.scalar(text("SELECT full_name FROM goldwise.users WHERE id=:owner"), {"owner": user_id})


def owned(db, user_id, conversation_id, *, lock=False):
    query = """SELECT id, title, updated_at, turns FROM goldwise.chat_conversations
               WHERE id=:id AND user_id=:owner"""
    row = db.execute(text(query + (" FOR UPDATE" if lock else "")),
                     {"id": conversation_id, "owner": user_id}).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Không tìm thấy cuộc trò chuyện.", headers=PRIVATE)
    return dict(row)


@router.get("")
def conversations(user_id: CurrentUser, db: DBSession, response: Response):
    response.headers.update(PRIVATE)
    rows = db.execute(text("""SELECT id, title, updated_at, turns FROM goldwise.chat_conversations
        WHERE user_id=:owner ORDER BY updated_at DESC, id DESC LIMIT :limit"""),
        {"owner": user_id, "limit": MAX_CONVERSATIONS}).mappings()
    return [dict(row) for row in rows]


@router.post("", status_code=201)
def create(user_id: CurrentUser, db: DBSession, response: Response):
    response.headers.update(PRIVATE)
    params = {"owner": user_id, "title": DEFAULT_TITLE}
    db.execute(text("SELECT id FROM goldwise.users WHERE id=:owner FOR UPDATE"), params)
    count = db.scalar(text("SELECT count(*) FROM goldwise.chat_conversations WHERE user_id=:owner"), params)
    if count >= MAX_CONVERSATIONS:
        raise HTTPException(409, "Đã đủ 50 cuộc trò chuyện. Hãy xóa một cuộc trò chuyện để tạo mới.", headers=PRIVATE)
    row = db.execute(text("""INSERT INTO goldwise.chat_conversations (user_id, title)
        VALUES (:owner, :title) RETURNING id, title, updated_at, turns"""), params).mappings().one()
    db.commit()
    return dict(row)


@router.get("/{conversation_id}")
def conversation(conversation_id: UUID, user_id: CurrentUser, db: DBSession, response: Response):
    response.headers.update(PRIVATE)
    row = owned(db, user_id, conversation_id)
    messages = db.execute(text("""SELECT m.role, m.content AS text FROM goldwise.chat_messages m
        JOIN goldwise.chat_conversations c ON c.id=m.conversation_id
        WHERE c.id=:id AND c.user_id=:owner AND m.turn_number <= :turns
        ORDER BY m.turn_number, m.role DESC"""),
        {"id": conversation_id, "owner": user_id, "turns": row["turns"]}).mappings()
    return {**row, "messages": [dict(message) for message in messages]}


@router.put("/{conversation_id}")
def rename(conversation_id: UUID, body: Rename, user_id: CurrentUser, db: DBSession, response: Response):
    response.headers.update(PRIVATE)
    title = safe_text(body.title, full_name(db, user_id))
    if title == REMOVED:
        raise HTTPException(422, "Hãy chọn tiêu đề không chứa thông tin nhạy cảm.", headers=PRIVATE)
    row = db.execute(text("""UPDATE goldwise.chat_conversations SET title=:title
        WHERE id=:id AND user_id=:owner RETURNING id, title, updated_at, turns"""),
        {"id": conversation_id, "owner": user_id, "title": title}).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Không tìm thấy cuộc trò chuyện.", headers=PRIVATE)
    db.commit()
    return dict(row)


@router.delete("/{conversation_id}", status_code=204)
def remove(conversation_id: UUID, user_id: CurrentUser, db: DBSession):
    result = db.execute(text("DELETE FROM goldwise.chat_conversations WHERE id=:id AND user_id=:owner"),
                        {"id": conversation_id, "owner": user_id})
    if result.rowcount != 1:
        raise HTTPException(404, "Không tìm thấy cuộc trò chuyện.", headers=PRIVATE)
    db.commit()
    return Response(status_code=204, headers=PRIVATE)


@router.delete("", status_code=204)
def remove_all(user_id: CurrentUser, db: DBSession):
    params = {"owner": user_id}
    db.execute(text("SELECT id FROM goldwise.users WHERE id=:owner FOR UPDATE"), params)
    db.execute(text("DELETE FROM goldwise.chat_conversations WHERE user_id=:owner"), params)
    db.commit()
    return Response(status_code=204, headers=PRIVATE)


def lookup_question(message: str) -> bool:
    question = normalized(message)
    return bool(explicit_intent(question) or market_request(message))


def lookup_follow_up(message: str) -> bool:
    question = normalized(message).strip(" ?.!")
    return bool(market_follow_up(question) or PERIOD.fullmatch(question)
                or (FOLLOW_UP.match(question) and (PERIOD.search(question) or len(question) < 32)))


def recent_context(db, user_id, conversation_id, turns, *, limit: int = 4):
    rows = db.execute(text("""SELECT m.content, m.context_allowed FROM goldwise.chat_messages m
        JOIN goldwise.chat_conversations c ON c.id=m.conversation_id
        WHERE c.id=:id AND c.user_id=:owner AND m.role='user' AND m.turn_number <= :turns
        ORDER BY m.turn_number DESC LIMIT :limit"""),
        {"id": conversation_id, "owner": user_id, "turns": turns, "limit": limit})
    context = []
    for row in rows:
        if not row.context_allowed:
            break
        context.append(row.content)
    return list(reversed(context))


def market_state(db, user_id, conversation_id, turns):
    return market_context(recent_context(db, user_id, conversation_id, turns, limit=MAX_TURNS))


def save_turn(db, user_id, conversation_id, expected_turns, question, answer):
    current = owned(db, user_id, conversation_id, lock=True)
    if current["turns"] != expected_turns:
        raise HTTPException(409, "Cuộc trò chuyện vừa thay đổi ở thiết bị khác. Hãy mở lại lịch sử.", headers=PRIVATE)
    name = full_name(db, user_id)
    user_text = safe_text(question, name) or REMOVED
    reply_text = safe_text(answer._history_reply or answer.reply, name)[:6000]
    context_allowed = (answer.accepted and not answer.reset_context and answer.draft is None and answer.target is None
                       and user_text != REMOVED and (lookup_question(question) or lookup_follow_up(question)))
    turn = expected_turns + 1
    params = {"id": conversation_id, "owner": user_id, "turn": turn}
    db.execute(text("""INSERT INTO goldwise.chat_messages
        (conversation_id, turn_number, role, content, context_allowed)
        VALUES (:id, :turn, 'user', :question, :context), (:id, :turn, 'assistant', :answer, false)"""),
        {**params, "question": user_text, "answer": reply_text or "Trợ lý chưa có phản hồi.", "context": context_allowed})
    first_title = " ".join(user_text.split())[:80] if user_text != REMOVED else "Hội thoại GoldWise AI"
    db.execute(text("""UPDATE goldwise.chat_conversations SET turns=:turn, updated_at=clock_timestamp(),
        title=CASE WHEN turns=0 AND title=:default_title THEN :first_title ELSE title END
        WHERE id=:id AND user_id=:owner"""), {**params, "default_title": DEFAULT_TITLE, "first_title": first_title})
    db.commit()
