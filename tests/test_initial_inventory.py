"""Check the teammate's stock calculation at the upload-to-SDP boundary."""

import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))

from stages.initial_inventory import estimate_from_history, initial_quantity
from stages.prepare_parameters import enrich_parameters


class InitialInventoryTests(unittest.TestCase):
    def test_complete_recent_blocks_are_averaged_without_safety_stock(self):
        history = pd.DataFrame({"store": ["s"] * 14, "item": ["a"] * 14,
                                "quantity": [100, 100] + [3] * 9 + [6] * 3})
        forecast = {"dataset": "scm_project", "item": "s / a", "category": "x",
                    "q_base": 4.0, "sigma_e": 2.0, "shelf_life_days": 3}
        result = estimate_from_history(history, forecast)
        self.assertEqual(result, {"initial_stock": 12, "initial_stock_source": "history_block_mean"})
        self.assertEqual(initial_quantity(result, 30), (12, "history_block_mean"))

    def test_long_episode_keeps_existing_stock_rule(self):
        history = pd.DataFrame({"quantity": [5] * 42})
        self.assertEqual(estimate_from_history(history, {"shelf_life_days": 8}), {})
        self.assertEqual(estimate_from_history(history, {"shelf_life_days": None}), {})

    def test_enrichment_writes_stock_and_source(self):
        history = pd.DataFrame({"store": ["s"] * 14, "item": ["a"] * 14,
                                "quantity": [2] * 14})
        params = pd.DataFrame([{"dataset": "scm_project", "item": "s / a", "category": "x",
                                "q_base": 2.0, "sigma_e": 1.0, "shelf_life_days": 7}])
        result = enrich_parameters(params, [history]).iloc[0]
        self.assertEqual(result["initial_stock"], 14)
        self.assertEqual(result["initial_stock_source"], "history_block_mean")


if __name__ == "__main__":
    unittest.main()
