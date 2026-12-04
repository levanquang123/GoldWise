from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from backend.app.auth import frontend_origin, router as auth_router
from backend.app.chat_history import router as chat_history_router
from backend.app.database import DatabaseConfigError
from backend.app.evaluation import router as evaluation_router
from backend.app.forecasts import router as forecasts_router
from backend.app.market import router as market_router
from backend.app.trade_assistant import router as trade_assistant_router
from backend.app.transactions import router as transactions_router

app = FastAPI(title="GoldWise API", version="0.1.0")
if frontend_origin == "*":
    raise ValueError("FRONTEND_ORIGIN must specify an explicit origin.")

app.add_middleware(
    CORSMiddleware, allow_origins=[frontend_origin], allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-GoldWise-Account"],
)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(transactions_router, prefix="/api/v1")
app.include_router(market_router, prefix="/api/v1")
app.include_router(evaluation_router, prefix="/api/v1")
app.include_router(forecasts_router, prefix="/api/v1")
app.include_router(trade_assistant_router, prefix="/api/v1")
app.include_router(chat_history_router, prefix="/api/v1")


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": [
            {"loc": issue["loc"], "msg": issue["msg"], "type": issue["type"]}
            for issue in error.errors()
        ]},
    )


@app.exception_handler(OperationalError)
@app.exception_handler(DatabaseConfigError)
async def unavailable_database(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "Cơ sở dữ liệu hiện chưa khả dụng."})


@app.get("/health", tags=["Health"])
def health() -> dict[str, str]:
    return {"status": "ok"}
