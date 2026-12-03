import csv
import hashlib
from io import StringIO
from datetime import date

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import func, select

from backend.app.config import PROJECT_ROOT
from backend.app.database import DBSession
from backend.app.tables import market_prices, ml_models, model_metrics, predictions, rolling_model_bundles

router = APIRouter(prefix="/evaluation", tags=["Đánh giá"])
RUN_ID = "sjc-v1-20261125"
ROLLING_VERSION = "sjc-rolling-v1.1"
RESULTS = PROJECT_ROOT / "ml/results" / RUN_ID
MODEL_NAMES = ("naive", "linear", "xgboost_v1")


class Scores(BaseModel):
    mae: float
    mse: float
    rmse: float
    mape_percent: float
    r2: float
    directional_accuracy_percent: float


class EvaluationModel(BaseModel):
    model_name: str
    version: str
    dataset_version: str
    selected: bool
    test_start: date
    test_end: date
    sample_count: int
    validation: Scores
    test: Scores


class BacktestPoint(BaseModel):
    observation_date: date
    target_date: date
    target_buy: float
    naive_prediction: float
    linear_prediction: float
    xgboost_v1_prediction: float


class LiveEvaluation(BaseModel):
    model_name: str
    version: str
    horizon_days: int
    buy_samples: int
    buy_mae: float | None
    sell_samples: int
    sell_mae: float | None


@router.get("/live")
def live_evaluations(db: DBSession, version: str | None = None) -> list[LiveEvaluation]:
    base = market_prices.alias("evaluation_base")
    actual = market_prices.alias("evaluation_actual")
    horizon = (predictions.c.target_date - base.c.business_date).label("horizon_days")
    buy_error = func.abs(predictions.c.predicted_price - actual.c.buy_price)
    sell_error = func.abs(predictions.c.predicted_sell_price - actual.c.sell_price)
    query = select(
        ml_models.c.model_name, ml_models.c.version, horizon,
        func.count(buy_error).label("buy_samples"), func.avg(buy_error).label("buy_mae"),
        func.count(sell_error).label("sell_samples"), func.avg(sell_error).label("sell_mae"),
    ).select_from(predictions).join(ml_models, predictions.c.model_id == ml_models.c.id).join(
        base, predictions.c.base_price_id == base.c.id,
    ).join(actual, predictions.c.actual_price_id == actual.c.id).where(
        predictions.c.publication_date.is_not(None),
    ).group_by(ml_models.c.model_name, ml_models.c.version, horizon).order_by(horizon, ml_models.c.model_name)
    if version is not None:
        query = query.where(ml_models.c.version == version)
    return [LiveEvaluation.model_validate(row) for row in db.execute(query).mappings()]


@router.get("/rolling")
def rolling_evaluation(db: DBSession) -> dict | None:
    evidence = db.scalar(select(rolling_model_bundles.c.evaluation).where(
        rolling_model_bundles.c.version == ROLLING_VERSION,
    ))
    return {"version": ROLLING_VERSION, **evidence} if evidence is not None else None


def evaluated_models(db: DBSession):
    query = (
        select(ml_models, model_metrics.c.test_start, model_metrics.c.test_end,
               model_metrics.c.sample_count, model_metrics.c.validation, model_metrics.c.test)
        .select_from(ml_models)
        .join(model_metrics, ml_models.c.id == model_metrics.c.model_id)
        .where(ml_models.c.version == RUN_ID)
        .order_by(ml_models.c.id)
    )
    return db.execute(query).mappings().all()


@router.get("/models")
def list_evaluations(db: DBSession) -> list[EvaluationModel]:
    return [
        EvaluationModel.model_validate({**row, "selected": row.feature_config["selected"]})
        for row in evaluated_models(db)
    ]


def registered_report(db: DBSession, filename: str) -> bytes:
    models = evaluated_models(db)
    if not models:
        raise HTTPException(503, "Kết quả đánh giá chưa được đăng ký.")
    try:
        content = (RESULTS / filename).read_bytes()
    except OSError:
        raise HTTPException(503, "Tệp đánh giá chưa khả dụng.") from None
    if hashlib.sha256(content).hexdigest() != models[0].feature_config["report_sha256"][filename]:
        raise HTTPException(503, "Tệp đánh giá không khớp lần chạy đã đăng ký.")
    return content


@router.get("/backtest")
def evaluation_backtest(db: DBSession) -> list[BacktestPoint]:
    csv_content = registered_report(db, "backtest_predictions.csv").decode("utf-8")
    return [BacktestPoint.model_validate(row) for row in csv.DictReader(StringIO(csv_content))]


@router.get("/backtest/chart", response_class=Response)
def evaluation_chart(db: DBSession) -> Response:
    return Response(registered_report(db, "backtest.png"), media_type="image/png")
