import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import discount_beta_pipeline as beta
import dynamic_discount_pipeline as pipeline
from model_b_sdp import SDPDynamicMarkdown


def history():
    """검증 기준 이전의 할인·비할인 판매 표본을 생성한다."""
    rng = np.random.default_rng(7)
    rows = []
    for sub, count in (("DIRECT", 240), ("POOLED", 40), ("SPARSE", 10)):
        for i in range(count):
            discount = [0, .1, .2, .3][i % 4]
            mean = 8 * np.exp(1.6 * -np.log1p(-discount))
            rows.append({"date": i + 1, "product_id": sub, "store_id": "A",
                         "quantity": int(rng.poisson(mean)), "discount_rate": discount,
                         "commodity": "CHEESES", "sub_commodity": sub})
    return pd.DataFrame(rows)


def test_mapping_discount_formula_and_cutoff():
    raw = pd.DataFrame([{"DAY": 1, "PRODUCT_ID": "x", "STORE_ID": "a", "QUANTITY": -2,
                         "SALES_VALUE": 8, "RETAIL_DISC": -2,
                         "product.COMMODITY_DESC": " cheeses ",
                         "product.SUB_COMMODITY_DESC": "  cream  cheese "},
                        {"DAY": 2, "PRODUCT_ID": "x", "STORE_ID": "a", "QUANTITY": 1,
                         "SALES_VALUE": 8, "RETAIL_DISC": -2,
                         "product.COMMODITY_DESC": "cheeses",
                         "product.SUB_COMMODITY_DESC": "cream cheese"}])
    prepared = beta.prepare_discount_history(raw, cutoff=1)
    assert len(prepared) == 1
    assert prepared.iloc[0]["quantity"] == 0
    assert prepared.iloc[0]["commodity"] == "CHEESE"
    assert prepared.iloc[0]["sub_commodity"] == "CREAM CHEESE"
    assert prepared.iloc[0]["discount_rate"] == pytest.approx(0.2)


def test_beta_direct_pooling_and_commodity_fallback():
    prepared = beta.prepare_discount_history(history())
    table = beta.estimate_discount_betas(prepared)
    sources = dict(zip(table.sub_commodity, table.beta_source))
    assert sources["DIRECT"] == "sub_direct"
    assert sources["POOLED"] == "empirical_bayes"
    assert sources["SPARSE"] == "commodity"
    assert table.final_beta.between(0, 3).all()


def test_out_of_range_beta_uses_parent_or_unavailable(monkeypatch):
    prepared = beta.prepare_discount_history(history())
    def fake_fit(part):
        if part.sub_commodity.nunique() > 1:
            return {"raw_beta": 1.0, "se": .1, "p_value": .01,
                    "n_obs": len(part), "n_discount": 80, "n_regular": 80}
        return {"raw_beta": 4.0, "se": .1, "p_value": .01,
                "n_obs": 240, "n_discount": 60, "n_regular": 180}
    monkeypatch.setattr(beta, "_fit_negative_binomial", fake_fit)
    row = beta.estimate_discount_betas(prepared, targets=[("CHEESE", "DIRECT")]).iloc[0]
    assert row.beta_source == "commodity" and row.final_beta == 1.0
    monkeypatch.setattr(beta, "_fit_negative_binomial", lambda part: {**fake_fit(part), "raw_beta": 4.0})
    row = beta.estimate_discount_betas(prepared, targets=[("CHEESE", "DIRECT")]).iloc[0]
    assert row.beta_source == "unavailable"


def test_sdp_zero_stock_zero_beta_and_monotonicity():
    table = pd.DataFrame([{"commodity": "TEST", "sub_commodity": "ITEM",
                           "final_beta": 1.5, "beta_source": "sub_direct"}])
    model = SDPDynamicMarkdown([3, 3, 3], 3, table, "TEST", "ITEM", I_max=24).solve()
    assert model.decide(3, 0).discount_percent == 0
    assert np.all(np.diff(model.policy[1:], axis=1) >= -1e-12)
    assert np.all(np.diff(model.policy[1:], axis=0) <= 1e-12)
    zero = SDPDynamicMarkdown([3, 3, 3], 3, table.assign(final_beta=0),
                              "TEST", "ITEM", I_max=24).solve()
    assert zero.policy[1:].max() == 0


def test_orchestrator_rejects_future_actual_and_missing_fields():
    future = pd.DataFrame([{"date": 5, "store_id": "A", "product_id": "X",
                            "q_base": 2, "actual": 3}])
    inventory = pd.DataFrame([{"store_id": "A", "product_id": "X", "current_inventory": 5,
                               "remaining_shelf_life": 2, "price": 1}])
    meta = pd.DataFrame([{"product_id": "X", "commodity": "TEST",
                          "sub_commodity": "ITEM", "shelf_life_days": 3}])
    with pytest.raises(ValueError, match="실제 판매"):
        pipeline.run_dynamic_discount_pipeline(history(), future, inventory, meta)
    with pytest.raises(ValueError, match="q_base"):
        pipeline.run_dynamic_discount_pipeline(history(), future.drop(columns=["actual", "q_base"]),
                                               inventory, meta)


def test_disposal_cost_rate_changes_the_discount_comparison():
    future = pd.DataFrame([{"date": day, "store_id": "A", "product_id": "X", "q_base": 2}
                           for day in (10, 11, 12)])
    base_inventory = {"store_id": "A", "product_id": "X", "current_inventory": 12,
                      "remaining_shelf_life": 3, "price": 1}
    meta = pd.DataFrame([{"product_id": "X", "commodity": "TEST", "sub_commodity": "ITEM",
                          "shelf_life_days": 3}])
    beta_table = pd.DataFrame([{"commodity": "TEST", "sub_commodity": "ITEM",
                                "final_beta": 1.5, "beta_source": "sub_direct"}])
    def result(rate):
        inventory = pd.DataFrame([{**base_inventory, "disposal_cost_rate": rate}])
        return pipeline.run_dynamic_discount_pipeline(pd.DataFrame(), future, inventory, meta,
                                                      refresh_beta=False, beta_table=beta_table).iloc[0]
    assert result(0)["disposal_cost_rate"] == 0
    assert result(.1)["disposal_cost_rate"] == .1
    assert result(.1)["expected_value"] < result(0)["expected_value"]
