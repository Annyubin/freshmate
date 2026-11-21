"""Checks for the user-only cumulative training boundary."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from new_data_pipeline import daily_panel
from local_api import store_history_path


MAPPING = {name: name for name in (
    "date", "store", "item", "quantity", "price", "discount", "traffic", "path", "commodity")}
CONFIG = {"mapping": MAPPING, "unit": "quantity", "discountMode": "rate", "fillMissingDays": False}


def test_same_day_reupload_replaces_sale_in_own_history(tmp_path):
    initial = ROOT / "sample-data/synthetic_store_sales.csv"
    _, _, _, history = daily_panel(initial, CONFIG)
    saved = tmp_path / "history.csv.gz"
    history.to_csv(saved, index=False, compression="gzip")
    replacement = history.iloc[[0]].copy()
    replacement["quantity"] = 99
    incoming = tmp_path / "replacement.csv"
    replacement.to_csv(incoming, index=False)
    _, _, _, merged = daily_panel(incoming, CONFIG, saved)
    assert len(merged) == len(history)
    key = (merged["store"] == replacement.iloc[0]["store"]) & (
        merged["item"] == replacement.iloc[0]["item"]) & (
        merged["date"] == replacement.iloc[0]["date"])
    assert merged.loc[key, "quantity"].tolist() == [99]


def test_history_paths_are_user_scoped(tmp_path, monkeypatch):
    import local_api
    monkeypatch.setattr(local_api, "RUN_DIR", tmp_path)
    assert store_history_path("owner-a") != store_history_path("owner-b")
    assert store_history_path("owner-a").parent.name == "owner-a"


def test_different_store_cannot_enter_same_model(tmp_path):
    initial = ROOT / "sample-data/synthetic_store_sales.csv"
    _, _, _, history = daily_panel(initial, CONFIG)
    saved = tmp_path / "history.csv.gz"
    history.to_csv(saved, index=False, compression="gzip")
    other = history.iloc[[0]].copy()
    other["store"] = "ANOTHER_STORE"
    incoming = tmp_path / "other.csv"
    other.to_csv(incoming, index=False)
    with pytest.raises(ValueError, match="한 매장 ID"):
        daily_panel(incoming, CONFIG, saved)
