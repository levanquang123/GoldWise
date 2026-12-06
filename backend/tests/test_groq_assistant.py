import json
import unittest
from datetime import date
from io import BytesIO
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from uuid import UUID

from fastapi import HTTPException, Response

from backend.app import assistant_dialogue, groq_assistant, trade_assistant
from backend.app.assistant_actions import require_portfolio


TODAY = date(2026, 12, 3)
OWNER = UUID(int=42)
PRODUCT = UUID(int=123)


def turn(intent="statistics", **overrides):
    return groq_assistant.Turn.model_validate({
        "intent": intent, "period": "last_month", "direction": "sell", "type": None, "product": None,
        "quantity_ref": None, "unit": None, "day_ref": None, **overrides,
    })


class GroqTransportTests(unittest.TestCase):
    def test_sends_only_protected_user_turns(self):
        reply = turn().model_dump_json()
        mock_response = BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": reply}}]}).encode())
        with patch.object(groq_assistant, "build_opener") as build:
            build.return_value.open.return_value = mock_response
            result, quantities, days = groq_assistant.classify(
                "synthetic-key", ["Tôi bán 2 chỉ ngày 02/12/2026, 15 triệu mỗi chỉ, phí 50000 đồng", "tháng trước?"], TODAY,
            )
        self.assertEqual(result, turn())
        self.assertEqual(quantities, {"QTY_1": groq_assistant.Quantity("2", "chi")})
        self.assertEqual(days, {"DATE_REF_1": date(2026, 12, 2)})
        request = build.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, groq_assistant.URL)
        self.assertIsInstance(build.call_args.args[0], groq_assistant.NoRedirect)
        self.assertEqual(build.return_value.open.call_args.kwargs, {"timeout": 5})
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "openai/gpt-oss-20b")
        self.assertTrue(payload["response_format"]["json_schema"]["strict"])
        message = json.loads(payload["messages"][1]["content"])[0]
        self.assertEqual(message, "Tôi bán QTY_1 chỉ ngày DATE_REF_1, [number] triệu mỗi chỉ, phí [number] đồng")
        self.assertNotIn("synthetic-key", request.data.decode())
        self.assertNotIn("tools", payload)

    def test_timeout_throttle_invalid_json_and_refusal_are_safe_errors(self):
        cases = (
            (TimeoutError("private body"), "TimeoutError"),
            (HTTPError(groq_assistant.URL, 429, "private body", {}, BytesIO()), "HTTP 429"),
            (BytesIO(b"private body"), "JSONDecodeError"),
            (BytesIO(b'{"choices":[{"finish_reason":"stop","message":{"refusal":"private body"}}]}'),
             "incomplete response"),
        )
        for effect, expected in cases:
            with self.subTest(case=expected), patch.object(groq_assistant, "build_opener") as build:
                opener = build.return_value.open
                if isinstance(effect, Exception):
                    opener.side_effect = effect
                else:
                    opener.return_value = effect
                with self.assertRaises(groq_assistant.Unavailable) as failure:
                    groq_assistant.classify("synthetic-key", ["Lịch sử mua bán"], TODAY)
                self.assertEqual(str(failure.exception), expected)
                self.assertEqual(opener.call_count, 1)


class GroqRoutingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict("os.environ", {"GOLDWISE_AI_MODE": "groq"}))
        self.key = self.enterContext(patch.object(groq_assistant, "configured_key", return_value="synthetic-key"))
        self.cloud = self.enterContext(patch.object(groq_assistant, "classify"))
        self.quota = self.enterContext(patch.object(trade_assistant, "reserve_quota"))
        self.tunnel = self.enterContext(patch.object(trade_assistant.ollama_tunnel, "credentials"))
        self.db = Mock()

    def chat(self, *messages):
        response = trade_assistant.chat(trade_assistant.ChatInput(messages=list(messages)), OWNER, self.db, Response())
        self.tunnel.assert_not_called()
        return response

    def test_signed_in_lookup_uses_authenticated_owner_and_cloud_context(self):
        self.cloud.return_value = (turn("statistics"), {}, {})
        with patch.object(assistant_dialogue, "answer_query", return_value="Số liệu tài khoản đã xác minh") as lookup:
            response = self.chat("Tháng này tôi bán bao nhiêu?", "Còn tháng trước?")
        self.assertTrue(response.ai_online)
        self.assertEqual(response.reply, "Số liệu tài khoản đã xác minh")
        lookup.assert_called_once()
        self.assertEqual(lookup.call_args.args[:3], (self.db, OWNER, ("statistics", ["thang truoc ban"])))
        self.quota.assert_called_once_with(self.db, OWNER)
        self.assertEqual(self.cloud.call_args.args[:2], ("synthetic-key", ["Tháng này tôi bán bao nhiêu?", "Còn tháng trước?"]))

    def test_price_and_identifiers_do_not_reach_groq(self):
        with patch.object(assistant_dialogue, "price_answer", return_value="130.400.000 đồng/lượng") as stored:
            self.assertEqual(self.chat("Giá vàng hôm nay bao nhiêu?").reply, "130.400.000 đồng/lượng")
        stored.assert_called_once()
        self.assertFalse(self.chat("Tra giúp số 0912345678").accepted)
        self.assertFalse(self.chat("Email của tôi là test@example.com").accepted)
        self.cloud.assert_not_called()
        self.quota.assert_not_called()

    def test_groq_fallback_retains_read_and_manual_flows(self):
        failures = (groq_assistant.Unavailable("HTTP 429"), groq_assistant.Unavailable("TimeoutError"),
                    groq_assistant.Unavailable("JSONDecodeError"))
        with patch.object(trade_assistant, "answer_query", return_value="Danh mục theo tài khoản") as basic:
            for failure in failures:
                with self.subTest(case=str(failure)):
                    self.cloud.side_effect = failure
                    reply = self.chat("Tôi đang giữ bao nhiêu vàng?")
                    self.assertEqual(reply.reply, "Danh mục theo tài khoản")
                    self.assertFalse(reply.ai_online)
            self.cloud.reset_mock(side_effect=True)
            self.quota.side_effect = HTTPException(429)
            self.assertEqual(self.chat("Tôi đang giữ bao nhiêu vàng?").reply, "Danh mục theo tài khoản")
            self.cloud.assert_not_called()
            self.key.return_value = None
            self.assertEqual(self.chat("Tôi đang giữ bao nhiêu vàng?").reply, "Danh mục theo tài khoản")
        self.assertEqual(basic.call_count, 5)
        require_portfolio()
        self.assertEqual(trade_assistant.availability(OWNER, Response())["provider"], "groq")

    def test_only_explicit_amounts_create_a_draft_without_writing(self):
        self.db.scalar.return_value = PRODUCT
        self.cloud.return_value = (
            turn("trade", type="BUY", product="SJC_HCM", quantity_ref="QTY_1", day_ref="YESTERDAY_REF", unit="gram"),
            {"QTY_1": groq_assistant.Quantity("2", "chi")}, {"YESTERDAY_REF": date(2026, 12, 2)},
        )
        reply = self.chat("Hôm qua tôi mua 2 chỉ vàng miếng SJC HCM, 12 triệu mỗi chỉ, không phí")
        self.assertEqual(reply.draft.quantity, 2)
        self.assertEqual(reply.draft.unit, "chi")
        self.assertEqual(reply.draft.unit_price, 12_000_000)
        self.assertEqual(reply.draft.fee, 0)
        self.db.execute.assert_not_called()
        self.db.commit.assert_not_called()
        missing = self.chat("Hôm qua tôi mua 2 chỉ vàng miếng SJC HCM, 12 triệu, không phí")
        self.assertIsNone(missing.draft)
        self.assertIn("tổng tiền hay đơn giá", missing.reply)

    def test_cloud_forecast_uses_current_forecast_service(self):
        self.cloud.return_value = (turn("forecast", period="tomorrow", direction="sell"), {}, {})
        with patch.object(assistant_dialogue, "forecast_lines", return_value=["Cửa hàng bán ra: 134.900.000 ₫/lượng"]) as forecast:
            result = self.chat("maii tui muon mua vang, dự báoo ntn")
        self.assertIn("134.900.000", result.reply)
        self.assertIn("tham khảo", result.reply)
        forecast.assert_called_once()
        self.assertEqual(forecast.call_args.args[2:], ("tomorrow", "sell"))

    def test_structured_market_intents_route_to_verified_data(self):
        with patch.object(assistant_dialogue, "forecast_lines", return_value=["Dự báo đã phát hành"]) as forecast:
            self.cloud.return_value = (turn("forecast", period="day_after_tomorrow"), {}, {})
            self.assertIn("Dự báo đã phát hành", self.chat("Cho xin mức chốt T+2").reply)
            self.assertEqual(forecast.call_args.args[2:], ("day_after_tomorrow", "sell"))
        with patch.object(assistant_dialogue, "trend_answer", return_value="Biến động từ dữ liệu iGold") as trend:
            self.cloud.return_value = (turn("market_trend", period="seven_days"), {}, {})
            self.assertIn("iGold", self.chat("Cho xin nhịp thị trường kim loại quý mới rồi").reply)
            self.assertEqual(trend.call_args.args[2:], ("seven_days", "sell"))
        with patch.object(assistant_dialogue, "current_quote") as quote:
            self.cloud.return_value = (turn("market", product="unsupported"), {}, {})
            self.assertEqual(self.chat("SJC ngoài ĐN giá nhiu nhỉ").reply, assistant_dialogue.SJC_SCOPE)
            quote.assert_not_called()
