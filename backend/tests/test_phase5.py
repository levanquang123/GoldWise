import secrets
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy import insert, select, text
from sqlalchemy.orm import Session

from backend.app.database import create_database_engine, get_session
from backend.app.main import app
from backend.app.market import IGOLD, OFFICIAL_SJC, VIETNAM
from backend.app.tables import market_prices, predictions
from backend.jobs.collect_market import sjc_product_id
from backend.jobs.manage_forecasts import close_at, publish, publish_comparisons, reconcile


class ForecastIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_database_engine()
        self.addCleanup(self.engine.dispose)
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver/api/v1/")
        self.addAsyncCleanup(self.client.aclose)

    async def test_evaluation_uses_registered_evidence(self):
        models = await self.client.get("evaluation/models")
        self.assertEqual(models.status_code, 200)
        reports = models.json()
        self.assertEqual(len(reports), 3)
        selected = next(model for model in reports if model["selected"])
        self.assertEqual((selected["model_name"], selected["test"]["mae"], selected["sample_count"]),
                         ("naive", 589000.0, 100))
        backtest = await self.client.get("evaluation/backtest")
        self.assertEqual(backtest.status_code, 200)
        self.assertEqual(len(backtest.json()), 100)
        self.assertEqual(backtest.json()[0]["target_date"], selected["test_start"])
        self.assertEqual(backtest.json()[-1]["target_date"], selected["test_end"])
        chart = await self.client.get("evaluation/backtest/chart")
        self.assertEqual(chart.headers["content-type"], "image/png")
        self.assertTrue(chart.content.startswith(b"\x89PNG"))
        self.assertEqual((await self.client.get("portfolio/forecast-impact")).status_code, 401)
        with self.engine.connect() as connection:
            exposed = connection.scalar(text("""
                SELECT count(*) FROM pg_roles
                WHERE rolname IN ('anon', 'authenticated', 'service_role')
                  AND (has_table_privilege(oid, 'goldwise.predictions', 'SELECT')
                    OR has_table_privilege(oid, 'goldwise.ml_models', 'SELECT')
                    OR has_table_privilege(oid, 'goldwise.model_metrics', 'SELECT'))
            """))
            self.assertEqual(exposed, 0)

    async def test_publish_link_actual_and_account_impact(self):
        with self.engine.connect() as connection, connection.begin() as outer:
            def session_override():
                with Session(connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_session] = session_override
            try:
                await self.verify_lifecycle(connection)
            finally:
                app.dependency_overrides.pop(get_session, None)
                outer.rollback()

    async def account(self):
        credentials = {"email": f"goldwise-forecast-{uuid4().hex}@example.com",
                       "password": secrets.token_urlsafe(18)}
        registered = await self.client.post("auth/register", json={**credentials, "full_name": "Forecast test"})
        self.assertEqual(registered.status_code, 201)
        logged_in = await self.client.post("auth/login", json=credentials)
        self.assertEqual(logged_in.status_code, 200)
        return {"Authorization": "Bearer " + logged_in.json()["access_token"]}

    async def verify_lifecycle(self, connection):
        product_id = sjc_product_id(connection)
        issued = datetime(2035, 1, 12, 9, tzinfo=VIETNAM)
        target = issued.date()
        base_day = target - timedelta(days=1)
        self.assertIsNone(publish(connection, now=issued)[0])
        quote = dict(product_id=product_id, buy_price=129_500_000, sell_price=134_500_000)
        connection.execute(insert(market_prices).values(
            **quote, source=OFFICIAL_SJC, business_date=target,
            observed_at=issued - timedelta(minutes=5), available_at=issued,
        ))
        self.assertIsNone(publish(connection, now=issued)[0])
        connection.execute(insert(market_prices).values(
            product_id=product_id, buy_price=129_100_000, sell_price=134_100_000,
            source=IGOLD, business_date=base_day, observed_at=None, available_at=issued - timedelta(hours=2),
        ))
        prediction_id, result = publish(connection, now=issued)
        self.assertEqual(result, "published")
        self.assertEqual(publish(connection, now=issued + timedelta(minutes=1)), (prediction_id, "already published"))
        self.assertIn("require 30", publish_comparisons(connection, prediction_id, now=issued))
        connection.execute(insert(market_prices), [
            dict(product_id=product_id, source=IGOLD, business_date=target - timedelta(days=days),
                 buy_price=128_000_000 + days * 10_000, sell_price=133_000_000 + days * 10_000,
                 observed_at=None, available_at=issued - timedelta(hours=1))
            for days in range(30, 1, -1)
        ])
        ml_issued = issued + timedelta(minutes=2)
        self.assertEqual(publish_comparisons(connection, prediction_id, now=ml_issued), "Published 2 ML forecast(s)")
        self.assertEqual(publish_comparisons(connection, prediction_id, now=ml_issued), "Both ML forecasts already published")
        first, second = await self.account(), await self.account()
        order = {"product_id": str(product_id), "type": "BUY", "quantity": "3", "unit": "chi",
                 "unit_price": "13200000", "fee": "0", "transaction_date": date(2025, 1, 1).isoformat()}
        self.assertEqual((await self.client.post("transactions", json=order, headers=first)).status_code, 201)
        with patch("backend.app.forecasts.datetime", wraps=datetime) as clock:
            clock.now.return_value = ml_issued.astimezone(timezone.utc)
            forecast = (await self.client.get("forecasts/latest")).json()
            self.assertEqual((forecast["status"], forecast["actual_price"]), ("active", None))
            self.assertIsNone(forecast["absolute_error"])
            self.assertEqual(forecast["model_name"], "naive")
            history = (await self.client.get("forecasts/history")).json()
            self.assertEqual({row["model_name"] for row in history if row["target_date"] == target.isoformat()},
                             {"naive", "linear", "xgboost_v1"})
            self.assertEqual(Decimal(forecast["predicted_price"]), Decimal("129100000"))
            impact = (await self.client.get("portfolio/forecast-impact", headers=first)).json()
            self.assertEqual(impact["status"], "ready")
            self.assertEqual(Decimal(impact["quantity_gram"]), Decimal("11.25"))
            self.assertEqual(Decimal(impact["value_change"]), Decimal("-120000"))
            another = (await self.client.get("portfolio/forecast-impact", headers=second)).json()
            self.assertEqual((another["status"], another["quantity_gram"]), ("no_holding", None))

        after_close = close_at(target) + timedelta(minutes=5)
        reconcile(connection, now=after_close)
        self.assertIsNone(connection.scalar(select(predictions.c.actual_price_id).where(
            predictions.c.id == prediction_id,
        )))
        connection.execute(insert(market_prices).values(
            **quote, source=IGOLD, business_date=target, observed_at=None, available_at=after_close,
        ))
        self.assertGreaterEqual(reconcile(connection, now=after_close), 1)
        self.assertEqual(reconcile(connection, now=after_close), 0)
        self.assertIn("outside", publish_comparisons(connection, prediction_id, now=after_close))
        with patch("backend.app.forecasts.datetime", wraps=datetime) as clock:
            clock.now.return_value = after_close.astimezone(timezone.utc)
            settled = (await self.client.get("forecasts/latest")).json()
            self.assertEqual(settled["status"], "settled")
            self.assertEqual(Decimal(settled["actual_price"]), Decimal("129500000"))
            self.assertEqual(Decimal(settled["absolute_error"]), Decimal("400000"))
            history = (await self.client.get("forecasts/history")).json()
            self.assertEqual([Decimal(row["actual_price"]) for row in history
                              if row["target_date"] == target.isoformat()], [Decimal("129500000")] * 3)
            self.assertEqual((settled["issued_at"], settled["predicted_price"]),
                             (forecast["issued_at"], forecast["predicted_price"]))
            expired = (await self.client.get("portfolio/forecast-impact", headers=first)).json()
            self.assertEqual(expired["status"], "no_forecast")
