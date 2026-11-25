from pathlib import Path
import sys
import json


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from pilot_item_discount import calculate
from panel_discount_beta import estimate_for_date


def test_snapshot_has_discount_decision_for_every_planned_item():
    snapshot = json.loads((ROOT / "public/data/forecast-dashboard.json").read_text(encoding="utf-8"))
    planned = [item for item in snapshot["items"] if item.get("simulation")]
    assert len(planned) == 160
    ready = [item for item in planned if item.get("dynamicDiscount", {}).get("status") == "ok"]
    assert len(ready) == 72
    assert all(len(item["dynamicDiscount"]["value_by_discount"]) == 6 for item in ready)


def test_supplied_estimator_uses_zero_sales_panel_for_gala():
    table = estimate_for_date(str(ROOT / "model/SCM_Project/data/cache/panel.parquet"), 701, "APPLES")
    row = table.loc[table["sub_commodity"].eq("APPLES GALA (BULK&BAG)")].iloc[0]
    assert row["beta_source"] == "sub_direct"
    assert 1.8 < row["final_beta"] < 2.1


def test_apple_discount_uses_panel_beta_instead_of_legacy_policy():
    result = calculate(
        "2007-02-21", "APPLES GALA (BULK&BAG)",
        ROOT / "public/data/forecast-dashboard.json",
        ROOT / "public/data/pilot-history.json.gz",
        ROOT / "model/SCM_Project/data/cache/trans_prod_raw.parquet",
    )["dynamicDiscount"]
    assert result["status"] == "ok"
    assert result["beta_source"] == "sub_direct"
    assert result["recommended_discount_percent"] == 20
    assert set(result["value_by_discount"]) == {"0%", "5%", "10%", "15%", "20%", "30%"}
