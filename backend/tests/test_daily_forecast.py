import json
from datetime import datetime
from email.message import Message
from io import StringIO
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from backend.app.market import VIETNAM
from backend.jobs import run_daily_forecast


def history_response(*points, **product_overrides) -> bytes:
    return json.dumps({
        "success": True,
        "statusCode": 200,
        "data": {
            "version": "1",
            "product": {
                "id": "sjc-gold-bar-1l-hcm", "source": "sjc", "branch": "ho-chi-minh",
                "currency": "VND", "unit": "luong", **product_overrides,
            },
            "range": "7d", "interval": "1d", "points": points,
        },
    }).encode()


def point(day, buy=130000000, sell=135000000, published_at=None):
    return {"date": day, "buy": buy, "sell": sell, "publishedAt": published_at or f"{day}T09:00:00Z"}


class DailyForecastTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(run_daily_forecast, "datetime", wraps=datetime))
        self.clock.now.side_effect = datetime(2026, 11, 29, 0, 30, tzinfo=VIETNAM).astimezone
        self.database = self.enterContext(patch.object(run_daily_forecast, "create_database_engine"))
        self.fetch = self.enterContext(patch.object(run_daily_forecast, "fetch_daily_close"))
        self.saved_input = self.enterContext(patch.object(run_daily_forecast.Path, "read_bytes"))
        self.saved_args = ["run_daily_forecast", "--input", "saved-response.json"]

    def test_read_only_check_validates_yesterday_without_accessing_database(self):
        self.saved_input.return_value = history_response(
            point("2026-11-27"), point("2026-11-28", 131000000), point("2026-11-29", 132000000),
        )
        with patch("sys.argv", self.saved_args), patch("sys.stdout", new_callable=StringIO) as output:
            self.assertEqual(run_daily_forecast.main(), 0)
        self.assertIn("close_date=2026-11-28 buy=131000000", output.getvalue())
        self.fetch.assert_not_called()
        self.database.assert_not_called()

    def test_production_clock_reads_the_production_day_without_writing(self):
        engine = self.database.return_value
        connection = engine.connect.return_value.__enter__.return_value
        connection.scalar.return_value = datetime(2026, 11, 30, 0, 30, tzinfo=VIETNAM)
        self.saved_input.return_value = history_response(point("2026-11-29"))
        with patch("sys.argv", [*self.saved_args, "--production-clock"]):
            self.assertEqual(run_daily_forecast.main(), 0)
        self.fetch.assert_not_called()
        self.clock.now.assert_not_called()
        engine.begin.assert_not_called()
        engine.dispose.assert_called_once()

    def test_rollover_while_downloading_stops_before_writing(self):
        engine = self.database.return_value
        connection = engine.connect.return_value.__enter__.return_value
        connection.scalar.side_effect = [
            datetime(2026, 11, 29, 23, 59, tzinfo=VIETNAM),
            datetime(2026, 11, 30, 0, 0, tzinfo=VIETNAM),
        ]
        self.saved_input.return_value = history_response(point("2026-11-28"))
        with patch("sys.argv", [*self.saved_args, "--production-clock"]):
            self.assertEqual(run_daily_forecast.main(), 1)
        engine.begin.assert_not_called()
        engine.dispose.assert_called_once()

    def test_missing_empty_or_incomplete_close_leaves_database_untouched(self):
        sources = (
            history_response(),
            history_response(point("2026-11-27"), point("2026-11-29")),
            history_response(point("2026-11-28", buy=None)),
            history_response(point("2026-11-28", sell=None)),
        )
        with patch("sys.argv", self.saved_args):
            for body in sources:
                with self.subTest(body=body):
                    self.saved_input.return_value = body
                    self.assertEqual(run_daily_forecast.main(), 2)
        self.database.assert_not_called()

    def test_source_failure_stops_after_reservation_without_retry(self):
        headers = Message()
        headers["Retry-After"] = "60"
        self.fetch.side_effect = HTTPError(run_daily_forecast.IGOLD_HISTORY_URL, 429, "Rate limited", headers, None)
        now = datetime(2026, 11, 29, 9, 30, tzinfo=VIETNAM)
        self.database.return_value.connect.return_value.__enter__.return_value.scalar.return_value = now
        with (
            patch("sys.argv", ["run_daily_forecast", "--apply", "--scheduled-ms", str(int(now.timestamp() * 1000))]),
            patch("sys.stdout", new_callable=StringIO) as output,
            patch.object(run_daily_forecast, "reserve_fetch", return_value="reserved"),
            patch.object(run_daily_forecast, "apply_daily_close") as store,
        ):
            self.assertEqual(run_daily_forecast.main(), 1)
        self.assertIn("http_status=429 retry_after_seconds=60", output.getvalue())
        self.fetch.assert_called_once_with()
        store.assert_not_called()

    def test_invalid_json_or_close_stops_before_database_access(self):
        sources = (
            b"<html>Unavailable</html>",
            history_response(point("2026-11-28"), branch="ha-noi"),
            history_response(point("2026-11-28"), unit="chi"),
            history_response(point("2026-11-28"), id="unexpected"),
            history_response(point("2026-11-28"), point("2026-11-28")),
            history_response(point("2026-11-28", buy=True)),
            history_response(point("2026-11-28", sell=129000000)),
            history_response(point("2026-11-28", published_at="2026-11-28T09:00:00")),
            history_response(point("2026-11-28", published_at="2026-11-29T09:00:00Z")),
        )
        with patch("sys.argv", self.saved_args):
            for body in sources:
                with self.subTest(body=body):
                    self.saved_input.return_value = body
                    self.assertEqual(run_daily_forecast.main(), 1)
        self.database.assert_not_called()

    def test_conflicting_saved_close_prevents_reconcile_and_publish(self):
        now = datetime(2026, 11, 29, 9, 31, tzinfo=VIETNAM)
        scheduled = int(now.replace(minute=30).timestamp() * 1000)
        engine = self.database.return_value
        engine.connect.return_value.__enter__.return_value.scalar.return_value = now
        engine.begin.return_value.__enter__.return_value.scalar.return_value = now
        self.fetch.return_value = history_response(point("2026-11-28"))
        with (
            patch("sys.argv", ["run_daily_forecast", "--apply", "--scheduled-ms", str(scheduled)]),
            patch.object(run_daily_forecast, "reserve_fetch", return_value="reserved"),
            patch.object(run_daily_forecast, "store_history", side_effect=ValueError("stored history conflicts")),
            patch.object(run_daily_forecast, "publish_morning") as publish,
        ):
            self.assertEqual(run_daily_forecast.main(), 1)
        publish.assert_not_called()

    def test_cron_refuses_fetch_outside_slot_or_after_a_reservation(self):
        now = datetime(2026, 11, 29, 9, 30, 31, tzinfo=VIETNAM)
        scheduled = int(now.timestamp() * 1000)
        clock = self.database.return_value.connect.return_value.__enter__.return_value.scalar
        with (
            patch("sys.argv", ["run_daily_forecast", "--apply", "--scheduled-ms", str(scheduled)]),
            patch.object(run_daily_forecast, "reserve_fetch", return_value="already_requested") as reserve,
        ):
            clock.return_value = now.replace(hour=10)
            self.assertEqual(run_daily_forecast.main(), 3)
            reserve.assert_not_called()
            clock.return_value = now
            self.assertEqual(run_daily_forecast.main(), 4)
            reserve.assert_called_once()
        self.fetch.assert_not_called()
