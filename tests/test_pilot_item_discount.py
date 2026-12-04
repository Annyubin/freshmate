from pathlib import Path
import sys
import json


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from pilot_item_discount import calculate
sys.path.insert(0, str(ROOT / "model"))
import pandas as pd
from final_beta_lookup import beta_table_for


def test_snapshot_has_discount_decision_for_every_planned_item():
    snapshot = json.loads((ROOT / "public/data/forecast-dashboard.json").read_text(encoding="utf-8"))
    planned = [item for item in snapshot["items"] if item.get("simulation")]
    # Team initial stock (초기재고/, k = 0): 1 item had no recent sales → no plan.
    assert len(planned) == 159
    ready = [item for item in planned if item.get("dynamicDiscount", {}).get("status") == "ok"]
    # Planned items missing from the final category table (category_shelf_life_v5) have no β.
    assert len(ready) == 140
    assert all(len(item["dynamicDiscount"]["value_by_discount"]) == 6 for item in ready)


def test_final_beta_table_matches_teammate_code_and_links_items():
    table = pd.read_csv(ROOT / "model/results/final_beta_table.csv")
    assert len(table) == 125 and (table["final_beta"] > 0).all() and (table["final_beta"] <= 3).all()
    gala = beta_table_for([("APPLES", "APPLES GALA (BULK&BAG)")]).iloc[0]
    assert gala["beta_source"] == "commodity_prior_fallback" and abs(gala["final_beta"] - 1.532271) < 1e-9
    banana = beta_table_for([("TROPICAL FRUIT", "BANANAS")]).iloc[0]
    assert banana["final_sub_commodity"] == "BANANA" and banana["beta_source"] == "sub_direct"
    # model/beta_final.py must stay a verbatim copy of the teammate's file.
    copy = (ROOT / "model/beta_final.py").read_text(encoding="utf-8").splitlines()[3:]
    original = (ROOT / "docs/teammate_v3/discount_beta_pipeline_v3.py").read_text(encoding="utf-8").splitlines()
    assert copy == original


def test_apple_discount_uses_panel_beta_instead_of_legacy_policy():
    result = calculate(
        "2018-02-21", "APPLES GALA (BULK&BAG)",
        ROOT / "public/data/forecast-dashboard.json",
        ROOT / "public/data/pilot-history.json.gz",
        ROOT / "model/SCM_Project/data/cache/trans_prod_raw.parquet",
    )["dynamicDiscount"]
    assert result["status"] == "ok"
    assert result["beta_source"] == "commodity_prior_fallback"
    assert abs(result["final_beta"] - 1.532271) < 1e-9
    # Demo scenario 혼돈형: 7-day items use k=0 → GALA stock 47 (block mean 46.3), no markdown needed.
    assert result["recommended_discount_percent"] == 0
    assert set(result["value_by_discount"]) == {"0%", "5%", "10%", "15%", "20%", "30%"}
