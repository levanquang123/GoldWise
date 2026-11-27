import unittest

import numpy as np
import pandas as pd

from ml.src.prepare import FEATURE_COLUMNS, assign_splits, before_origin, make_samples, source_history
from ml.src.train import direction, score


class PhaseFourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = source_history()
        cls.samples = assign_splits(make_samples(cls.history))

    def test_prices_and_targets_match_snapshot(self):
        self.assertEqual(len(self.history), 695)
        self.assertEqual(self.history["observation_date"].iloc[0], pd.Timestamp("2024-12-31"))
        self.assertEqual(self.history["observation_date"].iloc[-1], pd.Timestamp("2026-11-25"))
        self.assertTrue((self.history["sell"] >= self.history["buy"]).all())
        np.testing.assert_array_equal(self.samples["target_buy"].iloc[:-1], self.history["buy"].iloc[1:])
        self.assertTrue(pd.isna(self.samples["target_date"].iloc[-1]))
        self.assertEqual(self.samples["split"].iloc[-1], "unlabeled")

    def test_truncating_future_does_not_change_current_features(self):
        features = list(FEATURE_COLUMNS)
        for cut in (30, 250, 595):
            on_prefix = make_samples(self.history.iloc[:cut])
            pd.testing.assert_frame_equal(on_prefix[features], self.samples[features].iloc[:cut])
        sample = self.samples.iloc[29]
        self.assertEqual(sample["buy_ma_30"], self.history["buy"].iloc[:30].mean())
        self.assertEqual(sample["buy_lag_7"], self.history["buy"].iloc[22])

    def test_targets_do_not_cross_training_boundaries(self):
        train, validation, test = (
            self.samples[self.samples["split"].eq(split)] for split in ("train", "validation", "test")
        )
        self.assertEqual((len(train), len(validation), len(test)), (464, 99, 100))
        self.assertEqual(int(self.samples["split"].eq("boundary_purged").sum()), 2)
        self.assertLess(train["target_date"].max(), validation["observation_date"].min())
        self.assertLess(validation["target_date"].max(), test["observation_date"].min())
        refit = before_origin(self.samples[self.samples["split"].ne("warmup")], test["observation_date"].min())
        self.assertEqual(len(refit), 564)
        self.assertLess(refit["target_date"].max(), test["observation_date"].min())

    def test_naive_uses_current_price_and_flat_direction(self):
        test = self.samples[self.samples["split"].eq("test")]
        predictions = test["buy"].to_numpy()
        result = score(test, predictions)
        self.assertAlmostEqual(result["mae"], (test["target_buy"] - test["buy"]).abs().mean())
        flat_percent = (direction(test["target_buy"] - test["buy"]) == 0).mean() * 100
        self.assertAlmostEqual(result["directional_accuracy_percent"], flat_percent)
        np.testing.assert_array_equal(direction(np.array([-2, -1, 0, 1, 2])), [-1, 0, 0, 0, 1])


if __name__ == "__main__":
    unittest.main()
