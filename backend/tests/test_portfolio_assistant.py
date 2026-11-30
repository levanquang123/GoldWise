import json
import secrets
import unittest
from datetime import datetime, timedelta, timezone
from importlib import import_module
from io import BytesIO
from os import getenv
from urllib.error import URLError
from unittest.mock import patch
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import inspect, insert, select, text
from sqlalchemy.orm import Session

from backend.app import trade_assistant
from backend.app.database import create_database_engine, get_session
from backend.app.main import app
from backend.app.market import OFFICIAL_SJC, VIETNAM
from backend.app.tables import market_prices, products


class OllamaResponseTests(unittest.TestCase):
    def test_unavailable_or_bad_output_returns_controlled_error(self):
        for payload in ([], {"done_reason": "length"}, {"done_reason": "stop", "message": {"content": "{}"}}):
            with self.subTest(payload=payload), patch.object(trade_assistant, "urlopen",
                                                           return_value=BytesIO(json.dumps(payload).encode())):
                with self.assertRaises(HTTPException) as error:
                    trade_assistant.extract_ollama(["Mua thử 1 chỉ"], datetime.now(VIETNAM).date())
                self.assertEqual(error.exception.status_code, 503)
        with patch.object(trade_assistant, "urlopen", side_effect=URLError("offline")):
            with self.assertRaises(HTTPException) as error:
                trade_assistant.extract_ollama(["Mua thử 1 chỉ"], datetime.now(VIETNAM).date())
            self.assertEqual(error.exception.status_code, 503)


class PortfolioAssistantIntegration(unittest.TestCase):
    def test_read_prepare_confirm_and_account_isolation(self):
        engine = create_database_engine()
        self.addCleanup(engine.dispose)
        with engine.connect() as connection, connection.begin() as outer:
            if not inspect(connection).has_table("assistant_confirmations", schema="goldwise"):
                migration = import_module("backend.migrations.versions.0007_assistant_confirmations")
                with Operations.context(MigrationContext.configure(connection)):
                    migration.upgrade()
            self.check_private_tables(connection)
            product = connection.scalar(insert(products).values(
                name="Assistant integration fixture", brand="Test", gold_type="Test", region="Test",
            ).returning(products.c.id))

            def sessions():
                with Session(connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_session] = sessions
            try:
                with (
                    patch.dict("os.environ", {"GOLDWISE_AI_MODE": "portfolio"}),
                    patch("backend.app.assistant_actions.frontend_origin", "https://goldwise.levanquang.com"),
                    patch.object(trade_assistant, "extract_ollama") as model,
                    patch.object(trade_assistant, "extract") as paid_model,
                    TestClient(app, base_url="http://testserver/api/v1/") as client,
                ):
                    self.verify(client, connection, product)
                    model.assert_not_called()
                    paid_model.assert_not_called()
            finally:
                app.dependency_overrides.pop(get_session, None)
                outer.rollback()
        with engine.connect() as verification:
            self.assertIsNone(verification.scalar(select(products.c.id).where(products.c.id == product)))

    @unittest.skipUnless(getenv("GOLDWISE_TEST_OLLAMA") == "1", "Optional local Ollama smoke test")
    def test_real_model_and_ledger_confirmation(self):
        engine = create_database_engine()
        self.addCleanup(engine.dispose)
        with engine.connect() as connection, connection.begin() as outer:
            if not inspect(connection).has_table("assistant_confirmations", schema="goldwise"):
                with Operations.context(MigrationContext.configure(connection)):
                    import_module("backend.migrations.versions.0007_assistant_confirmations").upgrade()

            def sessions():
                with Session(connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_session] = sessions
            try:
                with (
                    patch.dict("os.environ", {"GOLDWISE_AI_MODE": "ollama"}),
                    patch("backend.app.assistant_actions.frontend_origin", "http://127.0.0.1:5173"),
                    TestClient(app, base_url="http://testserver/api/v1/") as client,
                ):
                    credentials = {"email": f"goldwise-ollama-{uuid4().hex}@example.com",
                                   "password": secrets.token_urlsafe(18)}
                    self.assertEqual(client.post("auth/register", json={
                        **credentials, "full_name": "Ollama smoke fixture",
                    }).status_code, 201)
                    login = client.post("auth/login", json=credentials)
                    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
                    messages = ["Hôm nay tôi mua 2 chỉ vàng miếng SJC tại TP.HCM, giá 24 triệu đồng."]
                    initial = client.post("trade-assistant", headers=headers, json={"messages": messages})
                    self.assertEqual(initial.status_code, 200, initial.text)
                    self.assertIsNone(initial.json()["draft"])
                    messages.extend(["24 triệu là tổng tiền.", "Phí 50 nghìn đồng."])
                    complete = client.post("trade-assistant", headers=headers, json={"messages": messages})
                    self.assertEqual(complete.status_code, 200, complete.text)
                    self.assertIsNotNone(complete.json()["draft"], complete.text)
                    self.assertEqual(client.get("transactions", headers=headers).json(), [])
                    preview = client.post("trade-assistant/preview", headers=headers, json={
                        "operation": "create", "draft": complete.json()["draft"],
                    })
                    self.assertEqual(preview.status_code, 200, preview.text)
                    self.assertIn("24.050.000 ₫", preview.json()["review"])
                    saved = client.post("trade-assistant/confirm", headers=headers, json={"token": preview.json()["token"]})
                    self.assertEqual(saved.status_code, 204, saved.text)
                    answer = client.post("trade-assistant", headers=headers, json={"messages": ["Giá vốn của tôi?"]})
                    self.assertEqual(answer.status_code, 200, answer.text)
                    self.assertIn("24.050.000 ₫", answer.json()["reply"])
                    self.assertEqual(len(client.get("transactions", headers=headers).json()), 1)
            finally:
                app.dependency_overrides.pop(get_session, None)
                outer.rollback()

    def check_private_tables(self, connection):
        for table in ("transactions", "assistant_confirmations"):
            name = f"goldwise.{table}"
            self.assertTrue(connection.scalar(text(
                "SELECT relrowsecurity FROM pg_class WHERE oid = to_regclass(:name)"
            ), {"name": name}))
            for role in ("anon", "authenticated", "service_role"):
                self.assertFalse(connection.scalar(text(
                    "SELECT has_table_privilege(:role, :name, 'SELECT, INSERT, UPDATE, DELETE')"
                ), {"role": role, "name": name}))

    def verify(self, client, connection, product):
        assistant = "trade-assistant"

        def account():
            credentials = {"email": f"goldwise-assistant-{uuid4().hex}@example.com", "password": secrets.token_urlsafe(18)}
            response = client.post("auth/register", json={**credentials, "full_name": "Assistant fixture"})
            self.assertEqual(response.status_code, 201, response.text)
            login = client.post("auth/login", json=credentials)
            self.assertEqual(login.status_code, 200, login.text)
            return {"Authorization": f"Bearer {login.json()['access_token']}"}

        first, second = account(), account()

        def chat(*messages, headers=first, status=200):
            response = client.post(assistant, headers=headers, json={"messages": messages})
            self.assertEqual(response.status_code, status, response.text)
            return response.json()

        def preview(action, headers=first, status=200):
            response = client.post(f"{assistant}/preview", headers=headers, json=action)
            self.assertEqual(response.status_code, status, response.text)
            return response.json()

        def confirm(token, headers=first, status=204):
            response = client.post(f"{assistant}/confirm", headers=headers, json={"token": token})
            self.assertEqual(response.status_code, status, response.text)

        def trades(headers=first):
            response = client.get("transactions", headers=headers)
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        chat("Tài sản của tôi", headers={}, status=401)
        available = client.get(f"{assistant}/availability", headers=first)
        self.assertEqual(available.json(), {"enabled": True, "provider": "portfolio"})
        fallback = chat("Hôm qua tôi mua 2 chỉ SJC")
        self.assertIsNone(fallback["draft"])
        self.assertIn("biểu mẫu", fallback["reply"])
        base = {"product_id": str(product), "type": "BUY", "quantity": "7.5", "unit": "gram",
                "unit_price": "3200000", "fee": "50000", "transaction_date": "2025-01-01"}
        buy = {"operation": "create", "draft": base}
        ready = preview(buy)
        self.assertIn("24.050.000 ₫", ready["review"])
        self.assertEqual(trades(), [])
        token = ready["token"]
        confirm(token, headers=second, status=400)
        payload, signature = token.rsplit(".", 1)
        altered = ("A" if signature[0] != "A" else "B") + signature[1:]
        confirm(f"{payload}.{altered}", status=400)
        confirm(token)
        confirm(token)
        self.assertEqual(len(trades()), 1)
        confirm(preview(buy)["token"], status=409)

        sale_draft = {**base, "type": "SELL", "quantity": "3.75", "unit_price": "4000000",
                      "transaction_date": "2025-02-05", "fee": "0"}
        confirm(preview({"operation": "create", "draft": {**sale_draft, "quantity": "100"}})["token"], status=409)
        confirm(preview({"operation": "create", "draft": sale_draft})["token"])
        purchase, sale = sorted(trades(), key=lambda row: row["id"])
        self.assertEqual(trades(second), [])
        self.assertIn("0 gram", chat("Tôi đang sở hữu bao nhiêu vàng?", headers=second)["reply"])
        chat(f"hủy giao dịch #{purchase['id']}", headers=second, status=404)
        preview({"operation": "delete", "expected": purchase}, headers=second, status=404)
        self.assertTrue(chat("hủy bản nháp")["reset_context"])
        self.assertEqual(len(trades()), 2)

        overview = chat("Giá vốn và lợi nhuận của tôi")["reply"]
        for fragment in ("3,75 gram", "12.025.000 ₫", "2.975.000 ₫", "chưa có báo giá"):
            self.assertIn(fragment, overview)
        now = datetime.now(timezone.utc)
        for observed in (now - timedelta(days=2), now + timedelta(hours=1)):
            connection.execute(insert(market_prices).values(
                product_id=product, source=OFFICIAL_SJC, business_date=observed.astimezone(VIETNAM).date(),
                observed_at=observed, available_at=observed, buy_price=145000000, sell_price=150000000,
            ))
            self.assertIn("chưa có báo giá", chat("Giá trị danh mục")["reply"])
        connection.execute(insert(market_prices).values(
            product_id=product, source=OFFICIAL_SJC, business_date=now.astimezone(VIETNAM).date(),
            observed_at=now, available_at=now, buy_price=145000000, sell_price=150000000,
        ))
        priced = chat("Giá trị danh mục và lợi nhuận")["reply"]
        self.assertIn("14.500.000 ₫", priced)
        self.assertIn("Tổng lãi/lỗ: 5.450.000 ₫", priced)
        history = chat("Lịch sử mua bán", "Còn tháng 02/2025?", "Chỉ bán")["reply"]
        self.assertIn(f"#{sale['id']}", history)
        self.assertNotIn(f"#{purchase['id']}", history)
        statistics = chat("Thống kê theo tháng")["reply"]
        self.assertIn("01/2025", statistics)
        self.assertIn("02/2025", statistics)
        self.assertIn("24.050.000 ₫", statistics)
        self.assertIn("15.000.000 ₫", statistics)
        self.assertIn("Không có", chat("Thống kê theo tháng", headers=second)["reply"])
        self.assertIn("Hãy nhập", chat("Lịch sử ngày 2025-02-31")["reply"])

        target = chat(f"sửa giao dịch #{sale['id']}")
        self.assertEqual(target["operation"], "update")
        action = {"operation": "update", "expected": target["target"], "draft": {**sale_draft, "fee": "50000"}}
        edit = preview(action)
        self.assertIn("14.950.000 ₫", edit["review"])
        self.assertEqual(trades()[0]["fee"], "0.00")
        stale = preview({**action, "draft": {**sale_draft, "fee": "10000"}})
        confirm(edit["token"])
        confirm(edit["token"])
        confirm(stale["token"], status=409)
        self.assertEqual(trades()[0]["fee"], "50000.00")

        blocked = preview({"operation": "delete", "expected": purchase})
        confirm(blocked["token"], status=409)
        self.assertEqual(len(trades()), 2)
        removal = chat(f"hủy giao dịch #{sale['id']}")
        self.assertEqual(removal["operation"], "delete")
        deletion = preview({"operation": "delete", "expected": removal["target"]})
        self.assertEqual(len(trades()), 2)
        confirm(deletion["token"])
        confirm(deletion["token"])
        self.assertEqual(len(trades()), 1)
