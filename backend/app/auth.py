from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from backend.app.auth_limits import limit_auth_attempt, password_slot
from backend.app.config import get_setting
from backend.app.database import DBSession
from backend.app.tables import auth_sessions, users

router = APIRouter(prefix="/auth", tags=["Tài khoản"])
hasher = PasswordHasher()
dummy_hash = hasher.hash("GoldWise dummy hash for absent users")
bearer = HTTPBearer(auto_error=False)
issuer = "goldwise"
audience = "goldwise-api"
token_lifetime = timedelta(minutes=30)
session_lifetime = timedelta(days=7)
frontend_origin = get_setting("FRONTEND_ORIGIN") or "http://127.0.0.1:5173"
local_http = urlsplit(frontend_origin).scheme == "http" and urlsplit(frontend_origin).hostname in {
    "127.0.0.1", "localhost", "::1"
}
secure_session = not local_http
session_cookie = "__Host-goldwise_session" if secure_session else "goldwise_session"


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[EmailStr, Field(max_length=254)]
    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]


class Register(Login):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    password: Annotated[SecretStr, Field(min_length=8, max_length=128)]


class User(BaseModel):
    id: UUID
    email: str
    full_name: str
    created_at: datetime


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"


public_fields = (users.c.id, users.c.email, users.c.full_name, users.c.created_at)


def jwt_secret() -> str:
    secret = get_setting("JWT_SECRET")
    if not secret or len(secret.encode()) < 32:
        raise HTTPException(503, "Xác thực chưa được cấu hình.")
    return secret


def unauthorized() -> HTTPException:
    return HTTPException(401, "Thông tin đăng nhập hoặc phiên truy cập không hợp lệ.",
                         headers={"WWW-Authenticate": "Bearer"})


def current_user_id(
    request: Request,
    db: DBSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UUID:
    if credentials is None:
        token = request.cookies.get(session_cookie)
        if not token:
            raise unauthorized()
        changes_data = request.method not in {"GET", "HEAD", "OPTIONS"}
        if changes_data:
            require_frontend_origin(request)
        user_id = db.scalar(select(auth_sessions.c.user_id).where(
            auth_sessions.c.token_hash == sha256(token.encode()).digest(),
            auth_sessions.c.expires_at > func.now(),
        ))
        expected_account = request.headers.get("x-goldwise-account")
        if user_id is None or ((changes_data or expected_account is not None) and expected_account != str(user_id)):
            raise unauthorized()
        return user_id
    return verify_bearer(credentials)


def verify_bearer(credentials: HTTPAuthorizationCredentials) -> UUID:
    try:
        payload = jwt.decode(
            credentials.credentials, jwt_secret(), algorithms=["HS256"],
            issuer=issuer, audience=audience,
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )
        return UUID(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized() from None


def require_frontend_origin(request: Request) -> None:
    if request.headers.get("origin") != frontend_origin:
        raise HTTPException(403, "Nguồn của yêu cầu phiên đăng nhập không hợp lệ.")


CurrentUser = Annotated[UUID, Depends(current_user_id)]


@router.post("/register", status_code=201)
def register(body: Register, request: Request, db: DBSession) -> User:
    limit_auth_attempt(request, registration=True)
    with password_slot():
        password_hash = hasher.hash(body.password.get_secret_value())
    command = insert(users).values(
        email=body.email.lower(),
        full_name=body.full_name,
        password_hash=password_hash,
    ).on_conflict_do_nothing().returning(*public_fields)
    row = db.execute(command).mappings().one_or_none()
    if row is None:
        raise HTTPException(409, "Email đã được đăng ký.")
    db.commit()
    return User.model_validate(dict(row))


def authenticate(body: Login, db: DBSession) -> UUID:
    row = db.execute(select(users.c.id, users.c.password_hash).where(
        func.lower(func.btrim(users.c.email)) == body.email.lower(),
    )).one_or_none()
    try:
        with password_slot():
            hasher.verify(row.password_hash if row else dummy_hash, body.password.get_secret_value())
    except (VerificationError, InvalidHashError):
        raise unauthorized() from None
    if row is None:
        raise unauthorized()
    return row.id


@router.post("/login")
def login(body: Login, request: Request, db: DBSession, response: Response) -> AccessToken:
    limit_auth_attempt(request)
    secret = jwt_secret()
    user_id = authenticate(body, db)

    now = datetime.now(timezone.utc)
    response.headers["Cache-Control"] = "no-store"
    token = jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + token_lifetime, "iss": issuer, "aud": audience},
        secret, algorithm="HS256",
    )
    return AccessToken(access_token=token)


@router.post("/session", status_code=204)
def start_session(body: Login, request: Request, db: DBSession) -> Response:
    require_frontend_origin(request)
    limit_auth_attempt(request)
    user_id = authenticate(body, db)
    db.execute(delete(auth_sessions).where(
        auth_sessions.c.user_id == user_id,
        auth_sessions.c.expires_at <= func.now(),
    ))
    if previous := request.cookies.get(session_cookie):
        db.execute(delete(auth_sessions).where(auth_sessions.c.token_hash == sha256(previous.encode()).digest()))
    token = token_urlsafe(32)
    db.execute(insert(auth_sessions).values(
        token_hash=sha256(token.encode()).digest(),
        user_id=user_id,
        expires_at=func.now() + session_lifetime,
    ))
    db.commit()
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.set_cookie(
        session_cookie, token, max_age=int(session_lifetime.total_seconds()),
        path="/", httponly=True, secure=secure_session, samesite="strict",
    )
    return response


@router.get("/me")
def me(user_id: CurrentUser, db: DBSession, response: Response) -> User:
    row = db.execute(select(*public_fields).where(users.c.id == user_id)).mappings().one_or_none()
    if row is None:
        raise unauthorized()
    response.headers["Cache-Control"] = "no-store"
    return User.model_validate(dict(row))


@router.post("/logout", status_code=204)
def logout(
    request: Request, db: DBSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Response:
    if credentials is not None:
        verify_bearer(credentials)
        return Response(status_code=204)
    require_frontend_origin(request)
    if token := request.cookies.get(session_cookie):
        db.execute(delete(auth_sessions).where(auth_sessions.c.token_hash == sha256(token.encode()).digest()))
        db.commit()
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(session_cookie, path="/", httponly=True, secure=secure_session, samesite="strict")
    return response
