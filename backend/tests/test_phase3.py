import secrets
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from sqlalchemy import insert, text
from sqlalchemy.orm import Session

from backend.app.database import create_database_engine, get_session
from backend.app.main import app
from backend.app.market import FRANKFURTER, OFFICIAL_SJC, VIETNAM
from backend.app.tables import market_prices, products
from backend.jobs.collect_market import SJC_URL, fetch_json, save_snapshot


class CollectorFailureTests(unittest.TestCase):
    def test_network_failure_retries_only_once(self):
        with (
            patch("backend.jobs.collect_market.urlopen", side_effect=URLError("fixture")) as fetch,
            patch("backend.jobs.collect_market.sleep") as pause,
        ):
            with self.assertRaises(URLError):
                fetch_json(SJC_URL, data=b"")
            self.assertEqual(fetch.call_count, 2)
            pause.assert_called_once_with(1)

    def test_rate_limit_does_not_retry_immediately(self):
        rate_limit = HTTPError(SJC_URL, 429, "fixture", None, None)
        with patch("backend.jobs.collect_market.urlopen", side_effect=rate_limit) as fetch:
            with self.assertRaises(HTTPError):
                fetch_json(SJC_URL, data=b"")
            fetch.assert_called_once()


class MarketIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_database_engine()
        self.addCleanup(self.engine.dispose)
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver/api/v1/")
        self.addAsyncCleanup(self.client.aclose)

    async def test_public_live_and_history(self):
        catalog = await self.client.get("market/products")
        product = next(row for row in catalog.json() if row["brand"] == "SJC")
        response = await self.client.get("market/latest", params={"product_id": product["id"]})
        self.assertEqual(response.status_code, 200)
        snapshot = response.json()
        for name, source in (("domestic", OFFICIAL_SJC), ("spot", "gold-api.com"), ("fx", FRANKFURTER)):
            self.assertIn(snapshot[name]["status"], ("current", "stale"))
            self.assertEqual(snapshot[name]["quote"]["source"], source)
        self.assertIsNone(snapshot["fx"]["quote"]["observed_at"])
        if snapshot["spot"]["status"] == snapshot["fx"]["status"] == "current":
            expected = (
                Decimal(snapshot["spot"]["quote"]["value"]) * Decimal(snapshot["fx"]["quote"]["value"])
                * Decimal("37.5") / Decimal("31.1034768")
            ).quantize(Decimal("0.01"))
            self.assertEqual(Decimal(snapshot["world_vnd_per_luong"]), expected)
        else:
            self.assertIsNone(snapshot["world_vnd_per_luong"])

        params = {"product_id": product["id"], "date_from": "2026-11-25", "date_to": "2026-11-25"}
        history = await self.client.get("market/history", params=params)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.json()), 1)
        row = history.json()[0]
        self.assertEqual(row["business_date"], "2026-11-25")
        self.assertEqual(row["source"], "igoldvn.com")
        self.assertIsNone(row["observed_at"])
        self.assertEqual(Decimal(row["buy_price"]), Decimal("129100000"))

        with self.engine.connect() as connection:
            self.assertEqual(connection.scalar(text("""
                SELECT count(*) FROM goldwise.market_prices
                WHERE source = 'igoldvn.com' AND business_date BETWEEN '2024-12-31' AND '2026-11-25'
            """)), 695)
            exposed = connection.scalar(text("""
                SELECT count(*) FROM pg_roles
                WHERE rolname IN ('anon', 'authenticated', 'service_role')
                  AND (has_table_privilege(oid, 'goldwise.market_prices', 'SELECT')
                    OR has_table_privilege(oid, 'goldwise.external_market_data', 'SELECT'))
            """))
            self.assertEqual(exposed, 0)

    async def test_valuation_freshness_and_external_dedup(self):
        with self.engine.connect() as connection, connection.begin() as outer:
            product_id = connection.scalar(insert(products).values(
                name="Market integration fixture", brand="Test", gold_type="Test", region="Test",
            ).returning(products.c.id))

            def session_override():
                with Session(connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_session] = session_override
            try:
                await self.verify_valuation(connection, product_id)
            finally:
                app.dependency_overrides.pop(get_session, None)
                outer.rollback()

    async def verify_valuation(self, connection, product_id):
        credentials = {"email": f"goldwise-market-{uuid4().hex}@example.com", "password": secrets.token_urlsafe(18)}
        registered = await self.client.post("auth/register", json={**credentials, "full_name": "Market test"})
        self.assertEqual(registered.status_code, 201)
        login = await self.client.post("auth/login", json=credentials)
        self.assertEqual(login.status_code, 200)
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        trade = {
            "product_id": str(product_id), "type": "BUY", "quantity": "1", "unit": "luong",
            "unit_price": "100000000", "fee": "0", "transaction_date": "2025-01-01",
        }
        self.assertEqual((await self.client.post("transactions", headers=headers, json=trade)).status_code, 201)
        now = datetime.now(timezone.utc)
        fx = {
            "source": FRANKFURTER, "series_code": "TEST_FX", "business_date": now.date(),
            "observed_at": None, "available_at": now, "value": Decimal("1"),
        }
        self.assertTrue(save_snapshot(connection, FRANKFURTER, fx))
        self.assertFalse(save_snapshot(connection, FRANKFURTER, fx))
        self.assertTrue(save_snapshot(connection, FRANKFURTER, {**fx, "value": Decimal("2")}))

        for age, expected_status in [(timedelta(days=2), "stale"), (timedelta(minutes=1), "current")]:
            observed = now - age
            connection.execute(insert(market_prices).values(
                product_id=product_id, source=OFFICIAL_SJC, business_date=observed.astimezone(VIETNAM).date(),
                observed_at=observed, available_at=now, buy_price=129500000, sell_price=134500000,
            ))
            result = await self.client.get("portfolio", headers=headers)
            self.assertEqual(result.status_code, 200)
            value = result.json()
            self.assertEqual(value["holdings"][0]["market_status"], expected_status)
            if expected_status == "stale":
                self.assertIsNone(value["market_value"])
                self.assertIsNone(value["unrealized_pl"])
            else:
                self.assertEqual(Decimal(value["market_value"]), Decimal("129500000"))
                self.assertEqual(Decimal(value["unrealized_pl"]), Decimal("29500000"))
