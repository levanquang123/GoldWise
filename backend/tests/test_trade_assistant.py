import unittest
from datetime import date
from importlib import import_module
from unittest.mock import Mock, patch
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from backend.app import trade_assistant as assistant
from backend.app.database import create_database_engine
from backend.app.main import app
from backend.app.trade_chat_amounts import confirmed_amounts


class TradeAssistantTests(unittest.TestCase):
    def test_amounts_are_derived_from_explicit_answers(self):
        cases = [
            (["Mua 2 chỉ SJC, giá 24 triệu"], (None, None)),
            (["Mua 2 chỉ SJC, giá 24 triệu", "24 triệu là tổng tiền", "Không phí"], ("12000000", "0")),
            (["Mua 2 chỉ SJC, 12 triệu mỗi chỉ, phí 50 nghìn", "Tôi sửa lại đơn giá thành 12,5 triệu đồng mỗi chỉ"], ("12500000", "50000")),
            (["Mua 2 chỉ SJC, 12 triệu mỗi chỉ, phí 50 nghìn", "Sửa lại phí -100000"], ("12000000", None)),
            (["Mua 2 chỉ SJC, đơn giá 24 triệu/lượng, không phí"], (None, "0")),
            (["Mua 2 chỉ SJC, tổng 24 triệu gồm phí 50 nghìn"], (None, "50000")),
        ]
        for messages, expected in cases:
            with self.subTest(messages=messages):
                self.assertEqual(confirmed_amounts(messages, "2", "chi"), expected)

    def test_out_of_scope_and_identifiers_do_not_call_model(self):
        messages = [
            ["Thời tiết hôm nay thế nào?"],
            ["Tôi mua 2 chỉ SJC.", "Viết code Python giúp tôi."],
            ["Tôi mua 2 chỉ SJC, số điện thoại của tôi là 0123456."],
        ]
        for items in messages:
            with (
                self.subTest(items=items),
                patch.object(assistant, "configured_key", return_value="test-key"),
                patch.object(assistant, "extract") as provider,
                patch.object(assistant, "reserve_quota") as quota,
            ):
                result = assistant.chat(assistant.ChatInput(messages=items), uuid4(), None, Response())
                self.assertFalse(result.accepted)
                self.assertIsNone(result.draft)
                provider.assert_not_called()
                quota.assert_not_called()

    def test_requires_login_and_does_not_run_without_configuration(self):
        with TestClient(app) as browser:
            response = browser.post("/api/v1/trade-assistant", json={"messages": ["Mua 2 chỉ SJC"]})
            self.assertEqual(response.status_code, 401)
        with patch.object(assistant, "configured_key", return_value=None), patch.object(assistant, "extract") as provider:
            with self.assertRaises(HTTPException) as error:
                assistant.chat(assistant.ChatInput(messages=["Mua 2 chỉ SJC"]), uuid4(), None, Response())
            self.assertEqual(error.exception.status_code, 503)
            provider.assert_not_called()

    def test_local_model_rejects_concurrent_turns_before_provider_call(self):
        with (
            patch.object(assistant, "ollama_enabled", return_value=True),
            patch.object(assistant, "extract_ollama") as provider,
            patch.object(assistant, "reserve_quota") as quota,
        ):
            self.assertTrue(assistant.OLLAMA_SLOT.acquire(blocking=False))
            try:
                with self.assertRaises(HTTPException) as error:
                    assistant.chat(assistant.ChatInput(messages=["Mua 2 chỉ SJC"]), uuid4(), None, Response())
                self.assertEqual(error.exception.status_code, 429)
            finally:
                assistant.OLLAMA_SLOT.release()
            provider.assert_not_called()
            quota.assert_not_called()

    def test_missing_fee_asks_without_proposing_a_draft(self):
        extraction = assistant.Extraction(
            intent="trade", type="BUY", product="SJC_HCM", quantity="2", unit="chi",
            unit_price="12000000", fee=None, transaction_date=date(2025, 1, 2),
        )
        with (
            patch.object(assistant, "configured_key", return_value="test-key"),
            patch.object(assistant, "extract", return_value=extraction),
            patch.object(assistant, "reserve_quota"),
        ):
            result = assistant.chat(assistant.ChatInput(messages=["Mua 2 chỉ SJC, 12 triệu mỗi chỉ"]), uuid4(), None, Response())
        self.assertIsNone(result.draft)
        self.assertIn("Phí giao dịch", result.reply)

    def test_complete_extraction_returns_a_reviewable_draft_without_writing(self):
        user, product = uuid4(), uuid4()
        db = Mock()
        db.scalar.return_value = product
        extraction = assistant.Extraction(
            intent="trade", type="BUY", product="SJC_HCM", quantity="2", unit="chi",
            unit_price="12000000", fee="50000", transaction_date=date(2025, 1, 2),
        )
        messages = ["Mua 2 chỉ SJC TP.HCM ngày 02/01/2025.", "12 triệu mỗi chỉ, phí 50 nghìn."]
        with (
            patch.object(assistant, "configured_key", return_value="test-key"),
            patch.object(assistant, "extract", return_value=extraction) as provider,
            patch.object(assistant, "reserve_quota") as quota,
        ):
            result = assistant.chat(assistant.ChatInput(messages=messages), user, db, Response())
        self.assertEqual(result.draft.product_id, product)
        self.assertEqual(str(result.draft.fee), "50000")
        self.assertEqual(provider.call_args.args[1], messages)
        quota.assert_called_once_with(db, user)
        db.execute.assert_not_called()
        db.commit.assert_not_called()

    def test_quota_is_shared_and_rejected_turns_rollback(self):
        engine = create_database_engine()
        self.addCleanup(engine.dispose)
        with engine.connect() as conn, conn.begin() as transaction:
            if not inspect(conn).has_table("trade_chat_quota", schema="goldwise"):
                migration = import_module("backend.migrations.versions.0006_trade_chat_quota")
                with Operations.context(MigrationContext.configure(conn)):
                    migration.upgrade()
            def total():
                return conn.scalar(text("SELECT requests FROM goldwise.trade_chat_quota WHERE bucket = 'global'"))

            user = uuid4()
            try:
                with Session(conn, join_transaction_mode="create_savepoint") as db:
                    conn.execute(text("DELETE FROM goldwise.trade_chat_quota WHERE bucket = 'global'"))
                    assistant.reserve_quota(db, user)
                self.assertEqual(total(), 1)
                with Session(conn, join_transaction_mode="create_savepoint") as db:
                    with self.assertRaises(HTTPException) as error:
                        assistant.reserve_quota(db, user)
                    self.assertEqual(error.exception.status_code, 429)
                self.assertEqual(total(), 1)
                conn.execute(text("UPDATE goldwise.trade_chat_quota SET requests = 120 WHERE bucket = 'global'"))
                with Session(conn, join_transaction_mode="create_savepoint") as db:
                    with self.assertRaises(HTTPException) as error:
                        assistant.reserve_quota(db, uuid4())
                    self.assertEqual(error.exception.status_code, 429)
                self.assertEqual(total(), 120)
            finally:
                transaction.rollback()
