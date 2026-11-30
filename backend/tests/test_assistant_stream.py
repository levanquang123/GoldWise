from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import ollama_tunnel, trade_assistant
from backend.app.auth import current_user_id
from backend.app.database import get_session
from backend.app.reply_stream import ReplyStream, active_reply


class AssistantStreamTests(TestCase):
    def test_ndjson_consumed_and_progress_reported_without_exposing_partial_json(self):
        class Upstream(BytesIO):
            status = 200

        upstream = Upstream(
            b'{"message":{"content":"part"},"done":false}\n'
            b'{"message":{"content":"ial"},"done":true,"done_reason":"stop"}\n'
        )
        phases = []
        token = active_reply.set(ReplyStream(phases.append))
        try:
            with patch.object(ollama_tunnel, "HTTPSConnection") as connection:
                connection.return_value.getresponse.return_value = upstream
                result = ollama_tunnel.chat({"stream": False}, ("id", "secret"))
                self.assertEqual(result["message"]["content"], "partial")
                self.assertEqual(phases, ["inference", "receiving"])
                self.assertIn(b'"stream": true', connection.return_value.request.call_args.args[2])
        finally:
            active_reply.reset(token)

    def test_authenticated_sse_progress_precedes_validated_reply(self):
        app = FastAPI()
        app.include_router(trade_assistant.router)
        app.dependency_overrides[current_user_id] = uuid4
        app.dependency_overrides[get_session] = lambda: None
        with TestClient(app) as client, patch.object(trade_assistant, "chat") as chat:
            chat.return_value = trade_assistant.ChatReply(reply="Đã kiểm tra.")
            response = client.post("/trade-assistant/stream", json={"messages": ["Kiểm tra"]})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("text/event-stream"))
        self.assertLess(response.text.index("event: progress"), response.text.index("event: reply"))
        self.assertIn("Đã kiểm tra.", response.text)
