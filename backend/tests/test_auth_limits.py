import unittest
from datetime import date
from unittest.mock import patch

from fastapi import HTTPException, Request

from backend.app import auth_limits
from backend.app.chat_privacy import REMOVED
from backend.app.groq_assistant import protect_messages


def request(host="192.0.2.3", client_header="203.0.113.5"):
    return Request({"type": "http", "client": (host, 4000),
                    "headers": [(b"cf-connecting-ip", client_header.encode())]})


class AuthLimitsTests(unittest.TestCase):
    def setUp(self):
        auth_limits.attempts.clear()
        self.addCleanup(auth_limits.attempts.clear)

    def test_login_budget_expires_and_registration_has_its_own_budget(self):
        with patch.object(auth_limits, "monotonic", return_value=100) as clock:
            for _ in range(20):
                auth_limits.limit_auth_attempt(request())
            with self.assertRaises(HTTPException) as blocked:
                auth_limits.limit_auth_attempt(request())
            self.assertEqual(blocked.exception.status_code, 429)
            auth_limits.limit_auth_attempt(request(), registration=True)
            auth_limits.limit_auth_attempt(request(host="192.0.2.4"))
            clock.return_value = 160
            auth_limits.limit_auth_attempt(request())

    def test_forwarded_header_is_only_used_behind_render_private_peer(self):
        with patch.object(auth_limits, "get_setting", return_value=None):
            self.assertEqual(auth_limits.source_address(request("10.0.0.1")), "10.0.0.1")
        with patch.object(auth_limits, "get_setting", return_value="true"):
            self.assertEqual(auth_limits.source_address(request("10.0.0.1")), "203.0.113.5")
            self.assertEqual(auth_limits.source_address(request("8.8.8.8")), "8.8.8.8")

    def test_password_work_sheds_load_without_leaking_a_slot(self):
        with auth_limits.password_slot(), auth_limits.password_slot(), auth_limits.password_slot():
            with self.assertRaises(HTTPException) as blocked, auth_limits.password_slot():
                self.fail("A fourth operation entered")
            self.assertEqual(blocked.exception.status_code, 429)
        with auth_limits.password_slot():
            pass


class ChatPrivacyTests(unittest.TestCase):
    def test_private_text_is_replaced_before_provider_even_if_caller_skips_the_route(self):
        examples = ["Tôi tên Người Mẫu, giao ở đường Mẫu", "mật khẩu của tôi là ví dụ",
                    "Bearer fixture.example", "a@example.test", "090 123 4567"]
        output, _, _ = protect_messages([*examples, "Giá vàng SJC ngày mai?"], date(2026, 12, 4))
        self.assertEqual(output[:-1], [REMOVED] * len(examples))
        self.assertEqual(output[-1], "Giá vàng SJC ngày mai?")
