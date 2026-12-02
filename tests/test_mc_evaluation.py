"""Offline Monte Carlo evaluation (scripts/mc_evaluation.py) agrees with the SDP's exact expectations."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mc_evaluation as mc  # noqa: E402


def test_monte_carlo_matches_sdp_expectation_and_uses_common_random_numbers():
    rows = [row for row in mc.load_items() if row["site_discount"] and row["inventory"] <= 200][:3]
    assert len(rows) == 3
    detail = mc.evaluate(rows, runs=400, multipliers=(1.0,), seed=7)
    for row in detail.itertuples():
        # Simulated revenue - disposal matches the SDP's exact expected value (Monte Carlo noise only).
        assert abs(row.mc_value - row.sdp_expected_value) <= 0.05 * abs(row.sdp_expected_value) + 0.5
    again = mc.evaluate(rows, runs=400, multipliers=(1.0,), seed=7)
    assert np.allclose(detail["mean_profit"], again["mean_profit"])  # fixed seed → reproducible


def test_no_discount_policy_never_discounts():
    rows = mc.load_items()[:2]
    detail = mc.evaluate(rows, runs=50, multipliers=(1.0,))
    assert (detail.loc[detail.policy == "none", "discount_day_rate"] == 0).all()
