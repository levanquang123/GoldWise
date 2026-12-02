import unittest
from os import environ
from unittest.mock import Mock, patch
from uuid import UUID

from fastapi.testclient import TestClient

from backend.app.auth import current_user_id
from backend.app.database import get_session
from backend.app.main import app


class ShadowAccessTests(unittest.TestCase):
    endpoint = "/api/v1/forecasts/shadow"
    owner = UUID(int=1)

    def setUp(self):
        self.client = self.enterContext(TestClient(app))
        self.db = Mock()
        self.db.execute.return_value.mappings.return_value = []
        self.enterContext(patch.dict(app.dependency_overrides, {get_session: lambda: self.db}))
        self.enterContext(patch.dict(environ, {"FORECAST_SHADOW_OWNER_ID": str(self.owner)}))

    def test_guest_and_other_account_cannot_query_private_forecasts(self):
        self.assertEqual(self.client.get(self.endpoint).status_code, 401)
        app.dependency_overrides[current_user_id] = lambda: UUID(int=2)
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 404)
        self.assertIn("no-store", response.headers["cache-control"])
        self.db.execute.assert_not_called()

    def test_owner_gets_private_uncached_response_and_unset_fails_closed(self):
        app.dependency_overrides[current_user_id] = lambda: self.owner
        response = self.client.get(self.endpoint)
        self.assertEqual(response.json(), [])
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        self.db.execute.assert_called_once()
        environ["FORECAST_SHADOW_OWNER_ID"] = "invalid"
        self.assertEqual(self.client.get(self.endpoint).status_code, 404)
        self.db.execute.assert_called_once()
