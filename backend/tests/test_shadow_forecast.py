import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID

from sqlalchemy.dialects import postgresql

from backend.app.market import VIETNAM
from backend.jobs import run_shadow_forecast as job


class ShadowForecastTests(unittest.TestCase):
    cutoff = datetime(2026, 12, 2, 20, tzinfo=VIETNAM)
    product_id = UUID(int=1)

    def closes(self):
        return [SimpleNamespace(
            id=index, business_date=(self.cutoff - timedelta(days=31 - index)).date(),
            buy_price=Decimal("130000000"), sell_price=Decimal("135000000"),
            available_at=self.cutoff - timedelta(days=30 - index, hours=10),
        ) for index in range(1, 31)]

    def test_cutoff_filter_uses_only_closed_igold_days_and_rejects_gap(self):
        connection = Mock()
        connection.execute.return_value.mappings.return_value.all.return_value = self.closes()
        rows = job.closes_at_cutoff(connection, self.product_id, self.cutoff)
        self.assertEqual(rows[-1].business_date.isoformat(), "2026-12-01")
        query = connection.execute.call_args.args[0].compile(dialect=postgresql.dialect())
        self.assertIn("available_at <=", str(query))
        self.assertIn(self.cutoff, query.params.values())
        self.assertIn(job.IGOLD, query.params.values())
        connection.execute.return_value.mappings.return_value.all.return_value = rows[1:]
        with self.assertRaises(job.MissingDailyClose):
            job.closes_at_cutoff(connection, self.product_id, self.cutoff)

    def test_approved_slot_sets_tomorrow_and_retries_do_not_overwrite(self):
        for forecast_id, expected in ((self.cutoff.date(), "stored"), (None, "already_stored")):
            with self.subTest(expected=expected):
                connection = Mock()
                issued = self.cutoff + timedelta(seconds=5)
                connection.scalar.side_effect = [issued, issued, forecast_id]
                with (patch.object(job, "closes_at_cutoff", return_value=self.closes()),
                      patch.object(job, "predict", return_value=Decimal("131000000"))):
                    self.assertEqual(job.publish_private(connection, self.product_id, self.cutoff, job.BUNDLE,
                                                         apply=True), expected)
                query = connection.scalar.call_args.args[0].compile(dialect=postgresql.dialect())
                self.assertIn("ON CONFLICT (policy, product_id, target_date) DO NOTHING", str(query))
                self.assertEqual(query.params["target_date"].isoformat(), "2026-12-03")
                self.assertEqual(query.params["issued_at"], issued)
                self.assertEqual(query.params["input_available_at"], self.closes()[-1].available_at)

    def test_future_or_late_write_never_loads_data(self):
        for now in (self.cutoff - timedelta(seconds=1), self.cutoff + timedelta(minutes=30)):
            with self.subTest(now=now):
                connection = Mock()
                connection.scalar.return_value = now
                self.assertEqual(job.publish_private(connection, self.product_id, self.cutoff, job.BUNDLE,
                                                     apply=True), "skipped")
                connection.execute.assert_not_called()

    def test_report_uses_same_settled_days_and_keeps_missing_actual_pending(self):
        connection = Mock()
        target = self.cutoff.date() + timedelta(days=1)
        records = [
            dict(target_date=target, target_at=job.close_at(target), actual_price=Decimal(150),
                 naive_price=Decimal(100), candidate_price=Decimal(120), updated_price=Decimal(140)),
            dict(target_date=target, target_at=job.close_at(target), actual_price=None),
        ]
        connection.execute.return_value.mappings.return_value.all.return_value = records
        summary = job.report(connection, self.product_id, self.cutoff + timedelta(days=2))
        self.assertEqual((summary["settled"], summary["awaiting_actual"]), (1, 1))
        self.assertEqual(summary["paired_with_updated"], {
            "samples": 1, "naive_price_mae_vnd": 50.0, "candidate_price_mae_vnd": 30.0, "updated_price_mae_vnd": 10.0,
        })
        self.assertEqual(summary["xgb_return_relative"]["directional_accuracy_percent"], 100)
        sql = str(connection.execute.call_args.args[0].compile(dialect=postgresql.dialect()))
        self.assertIn("shadow_actual.available_at >= goldwise.shadow_forecasts.target_at", sql)


if __name__ == "__main__":
    unittest.main()
