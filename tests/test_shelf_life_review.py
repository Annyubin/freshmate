"""Regression checks for reviewed shelf-life aliases."""

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))

from shelf_life import load_shelf_life
from shelf_life_review import approve, catalog, english_name, load_approvals, resolve, revoke, set_owner_days, review_items
from scm_discount_bridge import build_bridge


class ShelfLifeReviewTests(unittest.TestCase):
    def test_banana_demo_has_a_discount_result(self):
        snapshot = Path(__file__).resolve().parents[1] / "public/data/forecast-dashboard.json"
        item = next(row for row in json.loads(snapshot.read_text(encoding="utf-8"))["items"]
                    if row["id"] == "BANANAS")
        self.assertEqual(item["simulation"]["shelfLifeDays"], 3)
        self.assertEqual(item["dynamicDiscount"]["status"], "ok")

    def test_v5_exact_typo_unknown_and_korean_names(self):
        reference = catalog()
        shelf_map = load_shelf_life()
        empty = {"upload": {}, "demo": {}}
        self.assertEqual(resolve("APPLES GALA (BULK&BAG)", "upload", reference, empty, shelf_map)[1], 7)
        self.assertEqual(resolve("BANNANA", "upload", reference, empty, shelf_map)[1], 3)
        self.assertIsNone(resolve("BANNANNA", "upload", reference, empty, shelf_map)[1])
        self.assertIsNone(resolve("NEW PRODUCT", "upload", reference, empty, shelf_map)[1])
        self.assertIsNone(resolve("양파", "upload", reference, empty, shelf_map)[1])
        self.assertEqual(english_name("양파", reference), "ONIONS")
        self.assertEqual(english_name("APPLES GALA (BULK&BAG)", reference), "APPLES GALA (BULK&BAG)")

    def test_legacy_approval_requires_review_against_v5(self):
        reference = catalog()
        shelf_map = load_shelf_life()
        old = {"demo": {"bananas": {"target": "TROPICAL FRUIT - OTHER", "confirmedRawDays": 3.0}}, "upload": {}}
        self.assertEqual(resolve("BANANAS", "demo", reference, old, shelf_map)[2],
                         "approved_mapping_needs_review")

    def test_banana_spelling_alias_and_owner_days_override(self):
        reference = catalog()
        shelf_map = load_shelf_life()
        for name in ("BANANAS", "BANANA", "bananas"):
            self.assertEqual(resolve(name, "upload", reference, {"upload": {}, "demo": {}}, shelf_map)[1:],
                             (3, "category_shelf_life_v5.xlsx:verified_spelling_alias:BANNANA"))
        self.assertIsNone(resolve("BANANA CHIPS", "upload", reference,
                                  {"upload": {}, "demo": {}}, shelf_map)[1])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "approvals.json"
            set_owner_days("upload", "BANANAS", 4, path)
            saved = load_approvals(path)
            self.assertEqual(resolve("BANANAS", "upload", reference, saved, shelf_map),
                             (4.0, 4, "owner_entered_days"))
            self.assertEqual(review_items(["BANANAS"], "upload", reference, saved)[0]["status"], "approved")
            self.assertEqual(resolve("BANANAS", "demo", reference, saved, shelf_map)[1], 3)
            with self.assertRaises(ValueError):
                set_owner_days("upload", "BANANAS", 0, path)

    def test_approval_applies_only_in_its_scope_and_can_be_revoked(self):
        reference = catalog()
        shelf_map = load_shelf_life()
        candidate = reference["tropical fruit - other"]
        self.assertEqual(candidate["rawDays"], 3.0)
        self.assertTrue(any(row["group"] == "바나나·열대과일" for row in candidate["rows"]))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "approvals.json"
            self.assertEqual(resolve("BANANAS", "demo", reference, load_approvals(path), shelf_map)[1], 3)
            approve("demo", "BANANAS", candidate["name"], reference, path)
            saved = load_approvals(path)
            self.assertEqual(resolve("BANANAS", "demo", reference, saved, shelf_map),
                             (3.0, 3, "approved_alias:TROPICAL FRUIT - OTHER"))
            self.assertEqual(resolve("BANANAS", "upload", reference, saved, shelf_map)[2],
                             "category_shelf_life_v5.xlsx:verified_spelling_alias:BANNANA")
            approve("demo", "STARFRUIT CUP", candidate["name"], reference, path)
            self.assertEqual(resolve("STARFRUIT CUP", "upload", reference, load_approvals(path), shelf_map)[1], None)
            changed = copy.deepcopy(reference)
            changed["tropical fruit - other"]["rawDays"] = 4.0
            self.assertEqual(resolve("BANANAS", "demo", changed, saved, shelf_map)[2],
                             "approved_mapping_needs_review")
            revoke("demo", "BANANAS", path)
            self.assertEqual(resolve("BANANAS", "demo", reference, load_approvals(path), shelf_map)[1], 3)

    def test_unknown_catalog_value_cannot_be_approved(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                approve("demo", "BANANAS", "imaginary product", catalog(), Path(directory) / "approvals.json")

    def test_approved_alias_enters_real_discount_parameters(self):
        root = Path(__file__).resolve().parents[1] / "model"
        with tempfile.TemporaryDirectory() as directory:
            approvals = Path(directory) / "approvals.json"
            approve("demo", "BANANAS", "TROPICAL FRUIT - OTHER", catalog(), approvals)
            with patch.dict(os.environ, {"FRESHMATE_SHELF_LIFE_APPROVALS": str(approvals)}):
                _, params, _ = build_bridge(
                    root / "SCM_Project/forecast_share/forecast.csv",
                    root / "SCM_Project/forecast_share/series_info.csv",
                    root / "SCM_Project/data/category_shelf_life_v5.xlsx")
            banana = params.loc[params.item.eq("BANANAS")].iloc[0]
            self.assertEqual((banana.shelf_life_days_raw, banana.shelf_life_days), (3.0, 3))
            self.assertEqual(banana.shelf_life_source, "approved_alias:TROPICAL FRUIT - OTHER")


if __name__ == "__main__":
    unittest.main()
