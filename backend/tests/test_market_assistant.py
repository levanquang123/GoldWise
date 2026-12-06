import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID

from fastapi import Response

from backend.app import assistant_dialogue as dialogue, chat_history, trade_assistant


NOW = datetime(2026, 12, 4, 18, tzinfo=timezone.utc)
TODAY = date(2026, 12, 5)
PRODUCT = UUID(int=1)


def quote(day, buy, sell):
    return SimpleNamespace(business_date=day, buy_price=Decimal(buy), sell_price=Decimal(sell),
                           observed_at=NOW - timedelta(minutes=30), source="sjc.com.vn")


class MarketAssistantTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.db.scalar.return_value = PRODUCT
        self.live = self.enterContext(patch.object(dialogue, "latest_domestic", return_value={
            PRODUCT: quote(TODAY, "134000000", "138000000"),
        }))
        self.history = self.enterContext(patch.object(dialogue, "domestic_history", side_effect=self.closes))
        self.forecasts = self.enterContext(patch.object(dialogue, "forecasts_for_days", side_effect=self.issued))

    def closes(self, db, product, start, end, limit, *, available_by):
        self.assertEqual(available_by, NOW)
        return [quote(end, "135000000", "138000000"), quote(start, "130000000", "140000000")]

    def issued(self, db, now, days):
        return [SimpleNamespace(target_date=day, forecast=SimpleNamespace(
            predicted_price=Decimal("134000000"),
            predicted_sell_price=Decimal("138000000") + (day - TODAY).days * 1_000_000,
            issued_at=now, base_date=TODAY - timedelta(days=1),
        )) for day in days]

    def answer(self, *messages):
        return dialogue.price_answer(self.db, list(messages), NOW)

    def test_quotes_signed_in_and_guest_without_drafts_or_provider(self):
        cases = (
            (["Giá vàng hôm nay bao nhiêu?"], "134.000.000", None),
            (["Giá vàng hôm nay bao nhiêu?", "Còn giá bán ra?"], "138.000.000", "Cửa hàng mua vào"),
            (["Nếu mua một lượng thì cần bao nhiêu tiền?", "Còn nửa lượng?"], "69.000.000", "bán nhận"),
            (["Nếu bán một lượng thì nhận được bao nhiêu?"], "134.000.000", "mua cần"),
        )
        with (patch.object(trade_assistant, "groq_reply") as provider,
              patch.object(trade_assistant, "datetime") as clock):
            clock.now.return_value = NOW
            for messages, wanted, unwanted in cases:
                with self.subTest(messages=messages):
                    body = trade_assistant.ChatInput(messages=messages)
                    for call in (
                        lambda: trade_assistant.price_chat(body, self.db, Response()),
                        lambda: trade_assistant.chat(body, PRODUCT, self.db, Response()),
                    ):
                        result = call()
                        self.assertIn(wanted, result.reply)
                        if unwanted:
                            self.assertNotIn(unwanted, result.reply)
                        self.assertIsNone(result.draft)
                        self.assertIsNone(result.target)
            provider.assert_not_called()
        self.db.commit.assert_not_called()

    def test_forecast_dates_comparison_and_missing_issuance(self):
        for text, offset in (("Dự báo giá vàng hôm nay thế nào?", 0),
                             ("Ngày mai giá vàng ra sao?", 1),
                             ("Ngày mốt giá vàng thế nào?", 2),
                             ("Ngày kia giá vàng thế nào?", 2),
                             ("Hai ngày nữa giá vàng thế nào?", 2)):
            with self.subTest(text=text):
                self.assertIn(f"{TODAY + timedelta(days=offset):%d/%m/%Y}", self.answer(text))
        follow_up = self.answer("Dự báo giá bán ra ngày mai thế nào?", "Còn ngày mốt?")
        self.assertIn("07/12/2026", follow_up)
        self.assertNotIn("Cửa hàng mua vào", follow_up)
        comparison = self.answer("So sánh dự báo giá bán ra hôm nay và ngày mai")
        self.assertIn("tăng 1.000.000", comparison)
        comparison = self.answer("Giá dự báo ngày mai có tăng so với hôm nay không?")
        self.assertIn("đi ngang", comparison)
        self.forecasts.side_effect = lambda db, now, days: [
            SimpleNamespace(target_date=day, forecast=None) for day in days]
        self.assertIn("chưa được phát hành", self.answer("Ngày mốt giá vàng thế nào?"))
        self.live.assert_not_called()

    def test_calendar_windows_percent_and_missing_edges(self):
        first = "Giá vàng thay đổi nhiều không trong 5 ngày qua?"
        result = self.answer(first)
        self.assertIn("30/11/2026–04/12/2026", result)
        self.assertIn("tăng 5.000.000 ₫/lượng (+3,85%)", result)
        self.assertIn("giảm 2.000.000 ₫/lượng (-1,43%)", result)
        self.assertIn("2 ngày có giá chốt", result)
        self.assertIn("iGold", result)
        self.assertIn("28/11/2026", self.answer(first, "Còn 7 ngày thì sao?"))
        self.assertIn("28/11/2026", self.answer("Trong 7 ngày qua giá vàng tăng hay giảm?"))
        self.assertIn("30/11/2026", self.answer("Giá mua vào tuần này biến động thế nào?"))
        self.assertNotIn("Mua vào", self.answer("Giá bán ra thay đổi bao nhiêu phần trăm?"))
        self.assertIn("Báo giá gần nhất", self.answer("So với 5 ngày trước giá vàng chênh lệch bao nhiêu?"))
        self.history.side_effect = None
        self.history.return_value = [quote(date(2026, 12, 1), "130000000", "134000000")]
        result = self.answer(first)
        self.assertIn("đầu kỳ 30/11/2026 và giá chốt cuối kỳ 04/12/2026", result)
        self.assertNotIn("130.000.000", result)

    def test_locations_social_and_ambiguity(self):
        original = "Giá vàng SJC hiện tại bao nhiêu?"
        self.assertEqual(self.answer(original, "Ở Đà Nẵng thì sao?"), dialogue.SJC_SCOPE)
        self.assertEqual(self.answer("Giá vàng ở Đà Nẵng hôm nay bao nhiêu?"), dialogue.SJC_SCOPE)
        self.assertEqual(self.answer("Giá vàng ở Lâm Đồng hôm nay bao nhiêu?"), dialogue.SJC_SCOPE)
        self.assertEqual(self.answer("Giá vàng nhẫn ở Đà Nẵng?", "Ở TP.HCM thì sao?"), dialogue.SJC_SCOPE)
        self.assertIn("xem giá đã tăng giảm", self.answer("Giá vàng hôm nay ổn không?"))
        for text, expected in (
            ("Xin chào.", "Chào"), ("Bạn ổn ko?", "cảm ơn"), ("Cảm ơn nhé.", "Không có gì"),
            ("Tạm biệt!", "Hẹn gặp"), ("Tôi muốn tìm hiểu về vàng nhưng không biết bắt đầu từ đâu.", "Thị trường"),
        ):
            self.assertIn(expected, self.answer(text))
        self.live.assert_not_called()
        for text in ("Còn giá bán ra?", "Còn ngày mốt?", "Ở Đà Nẵng thì sao?",
                     "Còn 7 ngày thì sao?", "Còn nửa lượng?"):
            self.assertTrue(chat_history.lookup_follow_up(text))
