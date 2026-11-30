from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException, Response
from fastapi.testclient import TestClient

from backend.app import ollama_gateway, ollama_tunnel, trade_assistant


class OllamaTunnelTests(TestCase):
    def test_access_headers_sent_only_to_fixed_host_and_redirect_rejected(self):
        with patch.object(ollama_tunnel, "HTTPSConnection") as connection:
            client = connection.return_value
            client.getresponse.return_value.status = 302
            with self.assertRaises(OSError):
                ollama_tunnel.chat({}, ("demo-id", "demo-secret"))
            connection.assert_called_once_with(ollama_tunnel.HOST, timeout=15)
            client.request.assert_called_once()
            self.assertEqual(client.request.call_args.kwargs["headers"]["CF-Access-Client-Secret"], "demo-secret")
            client.close.assert_called_once()

    def test_offline_or_timeout_preserves_manual_flow(self):
        body = trade_assistant.ChatInput(messages=["Tôi mua 2 chỉ vàng SJC"])
        for is_online in (False, True):
            with (
                self.subTest(is_online=is_online),
                patch.object(ollama_tunnel, "credentials", return_value=("demo-id", "demo-secret")),
                patch.object(ollama_tunnel, "online", return_value=is_online),
                patch.object(ollama_tunnel, "mark_offline") as mark,
                patch.object(trade_assistant, "hosted_portfolio_enabled", return_value=True),
                patch.object(trade_assistant, "reserve_quota"),
                patch.object(trade_assistant, "extract_ollama", side_effect=HTTPException(503)) as extract,
            ):
                result = trade_assistant.chat(body, uuid4(), None, Response())
                self.assertFalse(result.ai_online)
                self.assertFalse(result.accepted)
                self.assertIsNone(result.draft)
                self.assertEqual(extract.call_count, int(is_online))
                self.assertEqual(mark.call_count, int(is_online))

    def test_gateway_exposes_only_health_and_bounded_chat(self):
        with TestClient(ollama_gateway.app) as client, patch.object(ollama_gateway, "forward") as forward:
            self.assertEqual(client.get("/api/tags").status_code, 404)
            self.assertEqual(client.post("/api/pull", json={}).status_code, 404)
            self.assertEqual(client.post("/api/chat", json={"model": "other", "stream": False}).status_code, 422)
            self.assertEqual(client.post("/api/chat", content=b"x" * 24577).status_code, 413)
            forward.assert_not_called()
            forward.return_value = {"models": [{"name": ollama_tunnel.MODEL}]}
            self.assertEqual(client.get("/health").json(), {"ready": True})
