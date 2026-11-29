import asyncio
import secrets
import unittest
from decimal import Decimal
from importlib import import_module
from uuid import UUID, uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, insert, inspect, select, text, update
from sqlalchemy.orm import Session

from backend.app.auth import frontend_origin, secure_session, session_cookie
from backend.app.database import create_database_engine, get_session
from backend.app.main import app
from backend.app.tables import auth_sessions, products, transactions, users


class PhaseTwoIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver/api/v1/")
        self.engine = create_database_engine()
        self.addAsyncCleanup(self.client.aclose)
        self.addCleanup(self.engine.dispose)

    async def account(self):
        credentials = {
            "email": f"goldwise-test-{uuid4().hex}@example.com",
            "password": secrets.token_urlsafe(18),
        }
        response = await self.client.post("auth/register", json={**credentials, "full_name": "GoldWise test"})
        self.assertEqual(response.status_code, 201)
        account_id = UUID(response.json()["id"])
        self.assertNotIn("password_hash", response.json())
        return account_id, credentials

    async def login(self, credentials):
        response = await self.client.post("auth/login", json=credentials)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    async def product_id(self):
        response = await self.client.get("market/products")
        self.assertEqual(response.status_code, 200)
        matching = [row["id"] for row in response.json() if row["brand"] == "SJC" and row["region"] == "TP. Hồ Chí Minh"]
        self.assertTrue(matching)
        return matching[0]

    @staticmethod
    def trade(product_id, kind, qty, price, *, unit="chi", day="2025-01-01", fee="0"):
        return {
            "product_id": product_id, "type": kind, "quantity": qty, "unit": unit,
            "unit_price": price, "transaction_date": day, "fee": fee,
        }

    async def test_accounts_ownership_and_ledger(self):
        with self.engine.connect() as connection, connection.begin() as outer:
            unquoted_product = connection.scalar(insert(products).values(
                name="Unquoted integration fixture", brand="Test", gold_type="Test", region="Test",
            ).returning(products.c.id))

            def session_override():
                with Session(connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_session] = session_override
            try:
                await self.verify_ledger(str(unquoted_product))
            finally:
                app.dependency_overrides.pop(get_session, None)
                outer.rollback()

    async def test_browser_session_survives_reopen_and_can_be_revoked(self):
        with self.engine.connect() as connection, connection.begin() as outer:
            if not inspect(connection).has_table("auth_sessions", schema="goldwise"):
                migration = import_module("backend.migrations.versions.0005_auth_sessions")
                with Operations.context(MigrationContext.configure(connection)):
                    migration.upgrade()
            self.assertTrue(connection.scalar(text("SELECT relrowsecurity FROM pg_class WHERE oid = 'goldwise.auth_sessions'::regclass")))
            for role in ("anon", "authenticated", "service_role"):
                self.assertFalse(connection.scalar(text(
                    "SELECT has_table_privilege(:role, 'goldwise.auth_sessions', 'SELECT, INSERT, UPDATE, DELETE')"
                ), {"role": role}))

            def session_override():
                with Session(connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_session] = session_override
            try:
                await self.verify_browser_session(connection)
            finally:
                app.dependency_overrides.pop(get_session, None)
                outer.rollback()

    async def verify_browser_session(self, connection):
        account_id, credentials = await self.account()
        other_id, other_credentials = await self.account()
        trusted = {"Origin": frontend_origin}
        untrusted = {"Origin": "https://other.example.com"}
        base = "https://api.goldwise.example/api/v1/"
        async with AsyncClient(transport=ASGITransport(app=app), base_url=base) as browser:
            preflight = await browser.options("transactions", headers={
                **trusted, "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-goldwise-account",
            })
            self.assertEqual(preflight.status_code, 200)
            self.assertEqual(preflight.headers["Access-Control-Allow-Origin"], frontend_origin)
            self.assertEqual((await browser.post("auth/session", headers=untrusted, json=credentials)).status_code, 403)
            response = await browser.post("auth/session", headers=trusted, json=credentials)
            self.assertEqual(response.status_code, 204)
            self.assertEqual(response.content, b"")
            cookie = response.headers["Set-Cookie"].lower()
            self.assertIn("httponly", cookie)
            self.assertIn("samesite=strict", cookie)
            self.assertIn("max-age=604800", cookie)
            self.assertEqual("; secure" in cookie, secure_session)
            self.assertEqual(response.headers["Access-Control-Allow-Credentials"], "true")
            token = browser.cookies[session_cookie]
            self.assertNotEqual(connection.scalar(select(auth_sessions.c.token_hash)), token.encode())
            goods = await self.product_id()
            entry = self.trade(goods, "BUY", "1", "13000000")
            self.assertEqual((await browser.post("transactions", headers=untrusted, json=entry)).status_code, 403)
            self.assertEqual((await browser.post("transactions", headers=trusted, json=entry)).status_code, 401)
            created = await browser.post("transactions", headers={**trusted, "X-GoldWise-Account": str(account_id)}, json=entry)
            self.assertEqual(created.status_code, 201)

        async with AsyncClient(transport=ASGITransport(app=app), base_url=base, cookies=browser.cookies) as reopened:
            result = await reopened.get("auth/me")
            self.assertEqual(result.json()["id"], str(account_id))
            self.assertEqual(len((await reopened.get("transactions")).json()), 1)
            self.assertEqual((await reopened.post("auth/logout", headers=untrusted)).status_code, 403)
            self.assertEqual((await reopened.post("auth/logout", headers=trusted)).status_code, 204)
            self.assertEqual((await reopened.get("auth/me", headers={"Cookie": f"{session_cookie}={token}"})).status_code, 401)
            self.assertEqual((await reopened.post("auth/session", headers=trusted, json=other_credentials)).status_code, 204)
            self.assertEqual((await reopened.get("transactions")).json(), [])
            transaction_path = f"transactions/{created.json()['id']}"
            self.assertEqual((await reopened.delete(
                transaction_path, headers={**trusted, "X-GoldWise-Account": str(account_id)},
            )).status_code, 401)
            self.assertEqual((await reopened.delete(
                transaction_path, headers={**trusted, "X-GoldWise-Account": str(other_id)},
            )).status_code, 404)
            connection.execute(update(auth_sessions).values(expires_at=func.now()))
            self.assertEqual((await reopened.get("auth/me")).status_code, 401)

    async def verify_ledger(self, product):
        self.assertEqual((await self.client.get("transactions")).status_code, 401)
        account_id, first_credentials = await self.account()
        second_id, second_credentials = await self.account()
        first = await self.login(first_credentials)
        second = await self.login(second_credentials)
        response = await self.client.get("auth/me", headers=first)
        self.assertEqual(response.json()["id"], str(account_id))
        self.assertNotEqual(account_id, second_id)
        duplicate = await self.client.post("auth/register", json={
            **first_credentials, "email": first_credentials["email"].upper(), "full_name": "Duplicate",
        })
        self.assertEqual(duplicate.status_code, 409)
        bad_login = await self.client.post("auth/login", json={**first_credentials, "password": "incorrect"})
        self.assertEqual(bad_login.status_code, 401)
        invalid = await self.client.post("auth/register", json={
            **first_credentials, "password": "secret!", "full_name": "Invalid",
        })
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn("secret!", invalid.text)
        self.assertEqual((await self.client.get("auth/me", headers={"Authorization": "Bearer invalid"})).status_code, 401)

        entries = [
            self.trade(product, "BUY", "2", "12000000"),
            self.trade(product, "BUY", "3", "14000000"),
            self.trade(product, "SELL", "2", "15000000"),
        ]
        rows = []
        for entry in entries:
            result = await self.client.post("transactions", headers=first, json=entry)
            self.assertEqual(result.status_code, 201)
            rows.append(result.json()["id"])

        self.assertEqual((await self.client.get("transactions", headers=second)).json(), [])
        self.assertEqual((await self.client.get("portfolio/holdings", headers=second)).json(), [])
        self.assertEqual((await self.client.put(f"transactions/{rows[0]}", headers=second, json=entries[0])).status_code, 404)
        self.assertEqual((await self.client.delete(f"transactions/{rows[0]}", headers=second)).status_code, 404)

        portfolio = (await self.client.get("portfolio", headers=first)).json()
        self.assertEqual(Decimal(portfolio["cost"]), Decimal("39600000"))
        self.assertEqual(Decimal(portfolio["realized_pl"]), Decimal("3600000"))
        self.assertIsNone(portfolio["market_value"])
        self.assertIsNone(portfolio["unrealized_pl"])
        self.assertIsNone(portfolio["total_pl"])
        self.assertEqual(Decimal(portfolio["holdings"][0]["quantity_gram"]), Decimal("11.25"))
        self.assertEqual(
            [row["id"] for row in (await self.client.get("transactions?type=SELL", headers=first)).json()],
            [rows[2]],
        )

        historical_sell = self.trade(product, "SELL", "1", "15000000", day="2024-12-31")
        self.assertEqual((await self.client.post("transactions", headers=first, json=historical_sell)).status_code, 409)
        oversell = self.trade(product, "SELL", "4", "15000000")
        self.assertEqual((await self.client.post("transactions", headers=first, json=oversell)).status_code, 409)
        invalid_date = self.trade(product, "BUY", "1", "15000000", day="2099-01-01")
        self.assertEqual((await self.client.post("transactions", headers=first, json=invalid_date)).status_code, 422)
        forged = {**entries[0], "user_id": str(second_id)}
        self.assertEqual((await self.client.post("transactions", headers=first, json=forged)).status_code, 422)

        update = dict(entries[0], fee="100")
        self.assertEqual((await self.client.put(f"transactions/{rows[0]}", headers=first, json=update)).status_code, 200)
        budget = (await self.client.get("portfolio", headers=first)).json()
        self.assertEqual(Decimal(budget["cost"]), Decimal("39600060"))
        self.assertEqual((await self.client.delete(f"transactions/{rows[0]}", headers=first)).status_code, 204)
        self.assertEqual((await self.client.delete(f"transactions/{rows[1]}", headers=first)).status_code, 409)
        invalid_edit = dict(entries[1], transaction_date="2025-01-02")
        self.assertEqual((await self.client.put(f"transactions/{rows[1]}", headers=first, json=invalid_edit)).status_code, 409)
        self.assertEqual(
            [row["id"] for row in (await self.client.get("transactions", headers=first)).json()],
            [rows[2], rows[1]],
        )
        self.assertEqual((await self.client.post("auth/logout", headers=first)).status_code, 204)

    async def test_concurrent_sales_serialize(self):
        account_id, credentials = await self.account()
        try:
            headers = await self.login(credentials)
            product = await self.product_id()
            buy = self.trade(product, "BUY", "0.5", "120000000", unit="luong", fee="10000")
            self.assertEqual((await self.client.post("transactions", headers=headers, json=buy)).status_code, 201)
            sale = self.trade(product, "SELL", "15", "4000000", unit="gram", fee="20000")
            results = await asyncio.gather(*(
                self.client.post("transactions", headers=headers, json=sale) for _ in range(2)
            ))
            self.assertEqual(sorted(response.status_code for response in results), [201, 409])
            portfolio = (await self.client.get("portfolio", headers=headers)).json()
            self.assertEqual(Decimal(portfolio["holdings"][0]["quantity_gram"]), Decimal("3.75"))
            self.assertEqual(Decimal(portfolio["cost"]), Decimal("12002000"))
            self.assertEqual(Decimal(portfolio["realized_pl"]), Decimal("11972000"))
        finally:
            with self.engine.begin() as connection:
                connection.execute(delete(transactions).where(transactions.c.user_id == account_id))
                connection.execute(delete(users).where(users.c.id == account_id))
            with self.engine.connect() as connection:
                self.assertIsNone(connection.scalar(select(users.c.id).where(users.c.id == account_id)))
