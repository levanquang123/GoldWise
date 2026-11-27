from functools import lru_cache
from pathlib import Path
from typing import Annotated, Iterator

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session

from backend.app.config import PROJECT_ROOT, get_setting


class DatabaseConfigError(ValueError):
    pass


def create_database_engine() -> Engine:
    raw_url = get_setting("DATABASE_URL")
    if not raw_url:
        raise DatabaseConfigError("Thiếu DATABASE_URL trong cấu hình backend.")
    try:
        url = make_url(raw_url)
    except (ArgumentError, ValueError):
        raise DatabaseConfigError("DATABASE_URL không đúng định dạng PostgreSQL.") from None

    host = url.host or ""
    if (
        url.drivername not in {"postgresql", "postgresql+psycopg"}
        or not host.endswith((".supabase.co", ".pooler.supabase.com"))
        or not url.username
        or not url.database
        or url.port != 5432
        or url.query
    ):
        raise DatabaseConfigError("Dùng URI Supabase Direct hoặc Session pooler (cổng 5432), bỏ query string.")

    password = get_setting("DATABASE_PASSWORD") or url.password
    if not password:
        raise DatabaseConfigError("Thiếu DATABASE_PASSWORD.")

    certificate = get_setting("DATABASE_SSL_ROOT_CERT")
    if not certificate or not (cert_path := PROJECT_ROOT / Path(certificate)).is_file():
        raise DatabaseConfigError("Đặt DATABASE_SSL_ROOT_CERT trỏ đến tệp chứng chỉ Supabase.")

    return create_engine(
        url.set(drivername="postgresql+psycopg", password=password),
        connect_args={"connect_timeout": 5, "sslmode": "verify-full", "sslrootcert": str(cert_path)},
        pool_pre_ping=True,
        hide_parameters=True,
    )


@lru_cache(maxsize=1)
def application_engine() -> Engine:
    return create_database_engine()


def get_session() -> Iterator[Session]:
    with Session(application_engine()) as session:
        yield session


DBSession = Annotated[Session, Depends(get_session)]
