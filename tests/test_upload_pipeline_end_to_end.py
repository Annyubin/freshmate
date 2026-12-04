"""Run the upload pipeline end to end: forecast -> beta (zero-sale days kept) -> SDP discount."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def test_upload_pipeline_produces_discount_decisions(tmp_path):
    sales = pd.read_csv(ROOT / "sample-data/synthetic_store_sales.csv")
    # Remove some rows so the pipeline must fill zero-sale days.
    kept = sales.drop(sales.sample(frac=0.15, random_state=1).index).copy()
    # The store's current stock on the item's last row (other rows empty), with remaining shelf life.
    kept["stock"], kept["remaining_shelf_life"] = None, None
    last_carrots = kept.index[kept["item"].eq("CARROTS")][-1]
    kept.loc[last_carrots, ["stock", "remaining_shelf_life"]] = [9, 2]
    kept.to_csv(tmp_path / "sales.csv", index=False)
    columns = ["date", "store", "item", "quantity", "price", "discount", "traffic", "path", "commodity",
               "stock", "remaining_shelf_life"]
    config = {"mapping": {name: name for name in columns}, "unit": "quantity", "category": "PRODUCE",
              "discountMode": "rate", "fillMissingDays": True, "runDiscount": True,
              "simulationBatches": 20, "fallbackShelfLifeDays": 7, "disposalCostRate": 0.05}
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "scripts"), str(ROOT / "model")])}
    subprocess.run([sys.executable, str(ROOT / "scripts/new_data_pipeline.py"), str(ROOT / "model"),
                    str(tmp_path / "sales.csv"), str(tmp_path / "config.json"), str(tmp_path / "out"), "--smoke"],
                   cwd=ROOT, env=env, check=True, capture_output=True, timeout=600)
    output = json.loads((tmp_path / "out/analysis.json").read_text(encoding="utf-8"))
    table = output["discount"]["betaTable"]
    # Final rules: only days that sold (15% of rows were removed, so fewer than 180),
    # and every item gets a positive β (own Sub β, dunnhumby item β, or Commodity β).
    sold_days = sales.drop(sales.sample(frac=0.15, random_state=1).index).groupby("item").size()
    assert all(0 < row["n_obs"] <= sold_days.max() for row in table)
    assert all(0 < row["final_beta"] <= 3 for row in table)
    assert {row["beta_source"] for row in table} <= {"sub_direct", "dunnhumby_sub", "commodity_fallback",
                                                    "commodity_prior_fallback", "global_prior_fallback"}
    decisions = output["discount"]["decisions"]
    assert decisions and all(row["status"] == "ok" for row in decisions)
    assert all(0 <= row["recommended_discount_percent"] <= 30 for row in decisions)
    # The upload is shaped like the demo dashboard so the same screens can show it.
    dashboard = output["dashboard"]
    assert dashboard["scope"] == "user" and len(dashboard["items"]) == 3
    for item in dashboard["items"]:
        assert len(item["qByH"]) == 7 and item["daily"] and item["decisionDate"]
        assert any(row["forecast"] is not None for row in item["daily"])
        assert item["simulation"]["baseInventoryPath"][0] == item["simulation"]["initialStock"]
        # Planning range for the product page comes from the item's validation error.
        assert item["quantiles"] and all(q95 >= q90 >= q for q, q90, q95 in
                                         zip(item["qByH"], item["quantiles"]["q90"], item["quantiles"]["q95"]))
    assert dashboard["evaluation"] and dashboard["evaluation"]["wape"] is not None
    assert all("원가율" not in row["message"] for row in decisions)
    # Uploaded stock replaces the team target as current stock and feeds the SDP.
    plans = {row["item"].split(" / ")[1]: row for row in output["inventoryPlans"]}
    assert plans["CARROTS"]["initialStock"] == 9 and plans["CARROTS"]["stockSource"] == "uploaded_stock"
    assert plans["CARROTS"]["remainingShelfLife"] == 2 and plans["CARROTS"]["planStock"] > 0
    assert plans["BANANAS"].get("stockSource") == "team_initial_stock"
    carrots = next(row for row in decisions if row["product_id"] == "CARROTS")
    assert carrots["current_inventory"] == 9 and carrots["remaining_shelf_life"] == 2
    assert carrots["input_source"] == "uploaded_stock_and_latest_observed_price"
    # Home/discount stock charts: expected stock paths ending at the expected waste.
    for row in decisions:
        none, sdp = row["inventory_path_no_discount"], row["inventory_path_sdp"]
        assert len(none) == len(sdp) == row["remaining_shelf_life"] + 1
        assert none[0] == sdp[0] == row["current_inventory"]
        rate = f'{int(row["recommended_discount_percent"])}%'
        assert abs(sdp[-1] - row["waste_by_discount"][rate]) < 0.05
    # Order status / order chart inputs used by the screens.
    for item in dashboard["items"]:
        assert item["sigma"] >= 0 and item["simulation"]["shelfLifeDays"] >= 1
