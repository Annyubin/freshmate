"""Expected sales/waste per discount come from the same SDP recursion as the value."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
from model_b_sdp import SDPDynamicMarkdown  # noqa: E402


def _model():
    table = pd.DataFrame({"commodity": ["T"], "sub_commodity": ["S"], "final_beta": [1.5], "beta_source": ["sub_direct"]})
    return SDPDynamicMarkdown(12, 5, table, "T", "S", I_max=60).solve()


def test_sales_plus_waste_equals_inventory_and_more_discount_sells_more():
    decision = _model().decide(5, 60)
    for rate in decision.value_by_discount:
        assert abs(decision.sales_by_discount[rate] + decision.waste_by_discount[rate] - 60) < 1e-6
    sales = [decision.sales_by_discount[f"{p}%"] for p in (0, 5, 10, 15, 20, 30)]
    assert all(b >= a - 1e-9 for a, b in zip(sales, sales[1:]))


def test_sales_and_waste_match_simulation():
    model = _model()
    decision = model.decide(5, 60)
    rng = np.random.default_rng(0)
    sold = left = 0.0
    runs = 20000
    for _ in range(runs):
        stock = 60
        for t in range(5, 0, -1):
            rate = 0.0 if t == 5 else model.policy[t, stock]
            units = min(stock, rng.poisson(model.demand_mean(t, rate)))
            sold += units
            stock -= units
        left += stock
    assert abs(sold / runs - decision.sales_by_discount["0%"]) < 0.2
    assert abs(left / runs - decision.waste_by_discount["0%"]) < 0.2
