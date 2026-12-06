import json
import secrets
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.chat_privacy import REMOVED
from backend.app import assistant_dialogue, groq_assistant
from backend.app.database import create_database_engine, get_session
from backend.app.main import app

BASE = "/api/v1/"
HISTORY = "trade-assistant/history"


class ChatHistoryIntegration(unittest.TestCase):
    def test_isolation_storage_context_and_deletion(self):
        engine = create_database_engine()
        self.addCleanup(engine.dispose)
        with engine.connect() as connection, connection.begin() as outer, TestClient(app) as client:
            def session_override():
                with Session(connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_session] = session_override
            try:
                self.verify_history(client, connection)
            finally:
                app.dependency_overrides.pop(get_session, None)
                outer.rollback()

    def verify_history(self, client, connection):
        def headers(name):
            credentials = {"email": f"goldwise-chat-{uuid4().hex}@example.com", "password": secrets.token_urlsafe(18)}
            self.assertEqual(client.post(BASE + "auth/register", json={**credentials, "full_name": name}).status_code, 201)
            response = client.post(BASE + "auth/login", json=credentials)
            self.assertEqual(response.status_code, 200)
            return {"Authorization": "Bearer " + response.json()["access_token"]}

        def send(owner, identifier, count, message):
            response = client.post(BASE + "trade-assistant/stream", headers=owner,
                json={"conversation_id": identifier, "expected_turns": count, "messages": [message]})
            self.assertEqual(response.status_code, 200)
            return {lines[0][7:]: json.loads(lines[1][6:]) for frame in response.text.split("\n\n")
                    if (lines := frame.splitlines()) and lines[0].startswith("event: ")}

        first, second = headers("Tài Khoản Thử Alpha"), headers("Tài Khoản Thử Beta")
        root = BASE + HISTORY
        self.assertEqual(client.get(root).status_code, 401)
        created = client.post(root, headers=first)
        self.assertEqual(created.status_code, 201)
        identifier = created.json()["id"]
        second_created = client.post(root, headers=second).json()["id"]
        item = root + "/" + identifier
        for verb in ("GET", "PUT", "DELETE"):
            options = {"json": {"title": "Đổi trái quyền"}} if verb == "PUT" else {}
            self.assertEqual(client.request(verb, item, headers=second, **options).status_code, 404)
        self.assertEqual(send(second, identifier, 0, "Dự báo giá vàng?")["error"]["status"], 404)
        self.assertEqual(send(first, identifier, 2, "Dự báo giá vàng?")["error"]["status"], 409)
        response = send(first, identifier, 0, "Dự báo giá vàng hôm nay ở giá bán ra?")["reply"]
        self.assertIsNone(response["draft"])
        follow_up = send(first, identifier, 1, "Còn ngày mai?")["reply"]
        self.assertIn("Dự báo giá chốt SJC", follow_up["reply"])
        self.assertIsNone(follow_up["draft"])
        upcoming = client.get(BASE + "forecasts/upcoming").json()
        if upcoming[1]["forecast"]:
            tomorrow = upcoming[1]["target_date"].split("-")
            self.assertIn("/".join(reversed(tomorrow)), follow_up["reply"])
            self.assertIn("Cửa hàng bán ra", follow_up["reply"])
            self.assertNotIn("Cửa hàng mua vào", follow_up["reply"])
        self.assertEqual(send(first, identifier, 1, "Còn ngày mai?")["error"]["status"], 409)
        send(first, identifier, 2, "Mật khẩu ví dụ: synthetic-only")
        saved = client.get(item, headers=first)
        self.assertEqual(saved.headers["cache-control"], "private, no-store")
        body = saved.json()
        self.assertTrue(body["title"].startswith("Dự báo giá vàng"))
        self.assertEqual([x["role"] for x in body["messages"]], ["user", "assistant"] * 3)
        self.assertEqual(body["messages"][-2]["text"], REMOVED)
        self.assertNotIn("synthetic-only", saved.text)
        self.assertTrue(all(set(message) == {"role", "text"} for message in body["messages"]))
        self.assertEqual(client.put(item, headers=first, json={"title": "Tài Khoản Thử Alpha"}).status_code, 422)
        self.assertEqual(client.put(item, headers=first, json={"title": "Dự báo cá nhân"}).json()["title"], "Dự báo cá nhân")
        self.assertEqual(client.delete(item, headers=first).status_code, 204)
        self.assertEqual(client.get(item, headers=first).status_code, 404)
        self.assertEqual(connection.scalar(text(
            "SELECT count(*) FROM goldwise.chat_messages WHERE conversation_id=:id"), {"id": identifier}), 0)
        self.assertEqual(client.post(root, headers=first).status_code, 201)
        self.assertEqual(client.delete(root, headers=first).status_code, 204)
        self.assertEqual(client.get(root, headers=first).json(), [])
        self.assertEqual([row["id"] for row in client.get(root, headers=second).json()], [second_created])

        market_chat = client.post(root, headers=first).json()["id"]
        self.assertIsNone(send(first, market_chat, 0, "Giá vàng hôm nay bao nhiêu?")["reply"]["draft"])
        follow_up = send(first, market_chat, 1, "Ở Đà Nẵng thì sao?")["reply"]
        self.assertIn("chỉ hỗ trợ báo giá vàng miếng SJC tại TP.HCM", follow_up["reply"])
        self.assertIsNone(follow_up["draft"])

        old_context = client.post(root, headers=first).json()["id"]
        with (patch.dict("os.environ", {"GOLDWISE_SOURCE_ROUTER": "1", "GOLDWISE_AI_MODE": "groq"}),
              patch.object(groq_assistant, "configured_key", return_value=None),
              patch.object(assistant_dialogue, "trend_answer", return_value="Biến động đã đối chiếu") as trend):
            self.assertIn("Biến động", send(first, old_context, 0,
                                          "Giá vàng biến động thế nào trong 5 ngày qua?")["reply"]["reply"])
            for turn in range(1, 7):
                self.assertIn("Biến động", send(first, old_context, turn,
                                              "Còn giá bán ra thì sao?")["reply"]["reply"])
            self.assertEqual(trend.call_args.args[2:], ("five_days", "sell"))
            self.assertEqual(send(second, old_context, 7, "Còn 7 ngày thì sao?")["error"]["status"], 404)
            self.assertEqual(trend.call_count, 7)
