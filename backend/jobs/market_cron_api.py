from os import getenv
from secrets import compare_digest
from threading import Lock
from typing import Annotated

from fastapi import Header, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from backend.app.database import DatabaseConfigError
from backend.app.main import app
from backend.jobs.collect_market import main as collect_market

run_lock = Lock()


@app.post("/internal/jobs/collect-market", include_in_schema=False)
def run_market_collector(
    authorization: Annotated[str, Header()] = "",
    x_market_scheduled_at: Annotated[int | None, Header(ge=0, le=9_999_999_999_999)] = None,
) -> dict[str, str]:
    token = getenv("MARKET_CRON_TOKEN")
    if not token or not compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})
    if not run_lock.acquire(blocking=False):
        raise HTTPException(409, "Market collection is already running")

    run = f"scheduled_at_ms={x_market_scheduled_at}" if x_market_scheduled_at is not None else "manual"
    try:
        print(f"market-cron {run} started", flush=True)
        try:
            failed = collect_market()
        except (DatabaseConfigError, SQLAlchemyError) as error:
            print(f"market-cron {run} database_error={type(error).__name__}", flush=True)
            raise HTTPException(503, "Market database unavailable") from None
        print(f"market-cron {run} exit_code={failed}", flush=True)
        if failed:
            raise HTTPException(503, "Market collection incomplete")
        return {"status": "ok"}
    finally:
        run_lock.release()
