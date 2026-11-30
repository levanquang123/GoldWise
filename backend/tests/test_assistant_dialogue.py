import json
from datetime import date
from unittest import TestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import Response

from backend.app import assistant_dialogue, trade_assistant
from backend.app.trade_chat_amounts import confirmed_amounts


class AssistantDialogueTests(TestCase):
    def test_model_receives_history_and_backend_resolves_scoped_period(self):
        messages = ["Nay tui lời nhiêu rùi?", "Thế còn tháng trước?"]
        response = {"done_reason": "stop", "message": {"content": json.dumps({
            "intent": "profit", "period": "last_month", "direction": "both",
        })}}
        owner = uuid4()
        db = Mock()
        with (
            patch.object(assistant_dialogue.ollama_tunnel, "chat", return_value=response) as model,
            patch.object(assistant_dialogue, "realized_in_period", return_value="Scopéd profit") as ledger,
        ):
            intent = assistant_dialogue.classify(messages, ("test", "test"))
            self.assertEqual(assistant_dialogue.answer(db, owner, intent, date(2026, 11, 30)), "Scopéd profit")
            self.assertEqual(json.loads(model.call_args.args[0]["messages"][-1]["content"]), messages)
            ledger.assert_called_once_with(db, owner, "thang truoc", date(2026, 11, 30))

    def test_online_query_uses_model_and_invalid_model_output_falls_back(self):
        body = trade_assistant.ChatInput(messages=["Tôi đang giữ bao nhiêu vàng?"])
        with (
            patch.object(trade_assistant, "hosted_portfolio_enabled", return_value=True),
            patch.object(trade_assistant.ollama_tunnel, "credentials", return_value=("test", "test")),
            patch.object(trade_assistant.ollama_tunnel, "online", return_value=True),
            patch.object(trade_assistant, "reserve_quota"),
            patch.object(assistant_dialogue, "classify", side_effect=ValueError),
            patch.object(trade_assistant.ollama_tunnel, "mark_offline") as offline,
            patch.object(trade_assistant, "answer_query", return_value="Kết quả tra cứu"),
        ):
            result = trade_assistant.chat(body, uuid4(), Mock(), Response())
            self.assertEqual(result.reply, "Kết quả tra cứu")
            self.assertIsNone(result.draft)
            offline.assert_called_once()

    def test_amount_before_and_after_unit(self):
        self.assertEqual(confirmed_amounts(["Hôm qua tui mua 2 chỉ, mỗi chỉ 14 triệu, không phí."], "2", "chi"),
                         ("14000000", "0"))
