"""Attach the protected forecast job to the existing Render application."""

from datetime import date
from os import environ, getenv
from secrets import compare_digest
from subprocess import TimeoutExpired, run
from sys import executable
from threading import Lock
from typing import Annotated

from fastapi import Header, HTTPException
from backend.jobs.market_cron_api import app


forecast_lock = Lock()


@app.post("/internal/jobs/publish-forecast", include_in_schema=False)
def publish_forecast(
    authorization: Annotated[str, Header()] = "",
    x_forecast_scheduled_at: Annotated[int | None, Header(ge=0, le=9_999_999_999_999)] = None,
    verify_date: date | None = None,
) -> dict[str, str]:
    return run_forecast(authorization, x_forecast_scheduled_at, verify_date=verify_date)


@app.post("/internal/jobs/shadow-forecast", include_in_schema=False)
def shadow_forecast(
    authorization: Annotated[str, Header()] = "",
    x_forecast_scheduled_at: Annotated[int | None, Header(ge=0, le=9_999_999_999_999)] = None,
) -> dict[str, str]:
    return run_forecast(authorization, x_forecast_scheduled_at, shadow=True)


def run_forecast(authorization, x_forecast_scheduled_at, *, verify_date=None, shadow=False):
    token = getenv("FORECAST_JOB_TOKEN")
    if not token or not compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})

    if shadow:
        if x_forecast_scheduled_at is None:
            raise HTTPException(422, "Shadow run requires its scheduled timestamp")
        if getenv("FORECAST_SHADOW_ENABLED") != "1":
            return {"status": "paused"}
        arguments = ["backend.jobs.run_shadow_forecast", "--apply", "--scheduled-ms", str(x_forecast_scheduled_at),
                     "--model", "/etc/secrets/shadow-model.json"]
    elif verify_date is not None:
        arguments = ["backend.jobs.replay_forecast", verify_date.isoformat()]
    elif getenv("FORECAST_PUBLISH_ENABLED") == "1":
        if x_forecast_scheduled_at is None:
            raise HTTPException(422, "Publication requires its scheduled timestamp")
        arguments = ["backend.jobs.run_daily_forecast", "--apply", "--scheduled-ms", str(x_forecast_scheduled_at)]
    else:
        print("forecast-cron publication paused", flush=True)
        return {"status": "paused"}

    if not forecast_lock.acquire(blocking=False):
        raise HTTPException(409, "Forecast job is already running")
    invocation = f"scheduled_at_ms={x_forecast_scheduled_at}" if x_forecast_scheduled_at is not None else "manual"
    try:
        print(f"forecast-cron {invocation} started shadow={shadow} verify_date={verify_date}", flush=True)
        result = run(
            [executable, "-u", "-m", *arguments],
            env={**environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
            timeout=120,
            check=False,
        )
        print(f"forecast-cron {invocation} exit_code={result.returncode}", flush=True)
        if result.returncode == 2 and verify_date is None:
            return {"status": "waiting_for_close"}
        if result.returncode == 3 and verify_date is None:
            return {"status": "skipped"}
        if result.returncode == 4 and not shadow and verify_date is None:
            return {"status": "already_requested"}
        if result.returncode != 0:
            raise HTTPException(503, "Forecast job failed")
        return {"status": "verified" if verify_date is not None else "ok"}
    except TimeoutExpired:
        print(f"forecast-cron {invocation} timed out", flush=True)
        raise HTTPException(504, "Forecast job timed out") from None
    finally:
        forecast_lock.release()
