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
    sales.drop(sales.sample(frac=0.15, random_state=1).index).to_csv(tmp_path / "sales.csv", index=False)
    columns = ["date", "store", "item", "quantity", "price", "discount", "traffic", "path", "commodity"]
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
    # Zero-sale days are part of the estimation sample, so every series keeps all 180 days.
    assert all(row["n_obs"] == 180 for row in table)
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
