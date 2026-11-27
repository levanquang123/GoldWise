from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from backend.app.config import get_setting
from backend.app.database import DBSession
from backend.app.tables import users

router = APIRouter(prefix="/auth", tags=["Tài khoản"])
hasher = PasswordHasher()
dummy_hash = hasher.hash("GoldWise dummy hash for absent users")
bearer = HTTPBearer(auto_error=False)
issuer = "goldwise"
audience = "goldwise-api"
token_lifetime = timedelta(minutes=30)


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
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UUID:
    if credentials is None:
        raise unauthorized()
    try:
        payload = jwt.decode(
            credentials.credentials, jwt_secret(), algorithms=["HS256"],
            issuer=issuer, audience=audience,
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )
        return UUID(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized() from None


CurrentUser = Annotated[UUID, Depends(current_user_id)]


@router.post("/register", status_code=201)
def register(body: Register, db: DBSession) -> User:
    command = insert(users).values(
        email=body.email.lower(),
        full_name=body.full_name,
        password_hash=hasher.hash(body.password.get_secret_value()),
    ).on_conflict_do_nothing().returning(*public_fields)
    row = db.execute(command).mappings().one_or_none()
    if row is None:
        raise HTTPException(409, "Email đã được đăng ký.")
    db.commit()
    return User.model_validate(dict(row))


@router.post("/login")
def login(body: Login, db: DBSession, response: Response) -> AccessToken:
    secret = jwt_secret()
    row = db.execute(select(users.c.id, users.c.password_hash).where(
        func.lower(func.btrim(users.c.email)) == body.email.lower(),
    )).one_or_none()
    try:
        hasher.verify(row.password_hash if row else dummy_hash, body.password.get_secret_value())
    except (VerificationError, InvalidHashError):
        raise unauthorized() from None
    if row is None:
        raise unauthorized()

    now = datetime.now(timezone.utc)
    response.headers["Cache-Control"] = "no-store"
    token = jwt.encode(
        {"sub": str(row.id), "iat": now, "exp": now + token_lifetime, "iss": issuer, "aud": audience},
        secret, algorithm="HS256",
    )
    return AccessToken(access_token=token)


@router.get("/me")
def me(user_id: CurrentUser, db: DBSession) -> User:
    row = db.execute(select(*public_fields).where(users.c.id == user_id)).mappings().one_or_none()
    if row is None:
        raise unauthorized()
    return User.model_validate(dict(row))


@router.post("/logout", status_code=204)
def logout(_: CurrentUser) -> Response:
    # The client discards its in-memory token. Issued tokens expire normally.
    return Response(status_code=204)
