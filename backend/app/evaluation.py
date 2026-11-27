import csv
import hashlib
from io import StringIO
from datetime import date

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select

from backend.app.config import PROJECT_ROOT
from backend.app.database import DBSession
from backend.app.tables import ml_models, model_metrics

router = APIRouter(prefix="/evaluation", tags=["Đánh giá"])
RUN_ID = "sjc-v1-20261125"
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
