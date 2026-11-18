import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
from discount_beta_pipeline import prepare_discount_history


def test_timestamp_dates_keep_calendar_weeks():
    history = pd.DataFrame({
        "date": pd.date_range("2026-03-01", periods=35),
        "product_id": "A", "store_id": "S", "quantity": 5,
        "commodity": "PRODUCE", "sub_commodity": "ASPARAGUS",
        "discount_rate": 0.2,
    })
    prepared = prepare_discount_history(history)
    assert prepared["week"].nunique() <= 6
    assert pd.api.types.is_datetime64_any_dtype(prepared["date"])
