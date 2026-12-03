"""The forecast already contains the recent discount level, so the SDP divides it back out."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "model"), str(ROOT / "scripts")]

from dynamic_discount_pipeline import run_dynamic_discount_pipeline  # noqa: E402
from recent_discount import demo_recent_discounts  # noqa: E402

BETA = 1.5


def _run(recent):
    future = pd.DataFrame([{"date": 100 + h, "store_id": "S", "product_id": "P", "q_base": 4.0} for h in range(1, 4)])
    stock = pd.DataFrame([{"store_id": "S", "product_id": "P", "current_inventory": 12, "remaining_shelf_life": 3,
                           "price": 1.0, "recent_discount_rate": recent}])
    meta = pd.DataFrame([{"product_id": "P", "commodity": "TROPICAL FRUIT", "sub_commodity": "AVOCADO",
                          "shelf_life_days": 3}])
    table = pd.DataFrame([{"commodity": "TROPICAL FRUIT", "sub_commodity": "AVOCADO", "final_beta": BETA,
                           "beta_source": "test", "n_obs": 50, "n_discount": 10}])
    return run_dynamic_discount_pipeline(pd.DataFrame(), future, stock, meta, refresh_beta=False,
                                         beta_table=table).iloc[0]


def test_recent_discount_is_divided_out_before_sdp():
    plain, corrected = _run(0.0), _run(0.2)
    assert plain["base_demand_factor"] == 1.0 and plain["q_by_day"] == plain["forecast_q_by_day"]
    assert corrected["base_demand_factor"] == pytest.approx(0.8 ** BETA, abs=1e-4)
    assert corrected["q_by_day"][0] == pytest.approx(4.0 * 0.8 ** BETA)
    assert corrected["forecast_q_by_day"][0] == 4.0
    # Less base demand → more expected waste with no discount.
    assert corrected["waste_by_discount"]["0%"] > plain["waste_by_discount"]["0%"]


def test_demo_recent_discounts_are_rates_between_0_and_90_percent():
    rates = demo_recent_discounts(701)
    assert rates and all(0.0 <= value <= 0.9 for value in rates.values())
    assert rates["ASPARAGUS"] > 0.3
