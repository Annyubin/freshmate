from pathlib import Path
import sys
import json


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from pilot_item_discount import calculate


def test_snapshot_has_discount_decision_for_every_planned_item():
    snapshot = json.loads((ROOT / "public/data/forecast-dashboard.json").read_text(encoding="utf-8"))
    planned = [item for item in snapshot["items"] if item.get("simulation")]
    assert len(planned) == 160
    assert all(item.get("dynamicDiscount", {}).get("status") == "ok" for item in planned)
    assert all(len(item["dynamicDiscount"]["value_by_discount"]) == 6 for item in planned)


def test_apple_discount_uses_transaction_history_instead_of_legacy_policy():
    result = calculate(
        "2007-02-21", "APPLES GALA (BULK&BAG)",
        ROOT / "public/data/forecast-dashboard.json",
        ROOT / "public/data/pilot-history.json.gz",
        ROOT / "model/SCM_Project/data/cache/trans_prod_raw.parquet",
    )["dynamicDiscount"]
    assert result["status"] == "ok"
    assert result["beta_source"] == "commodity"
    assert result["recommended_discount_percent"] == 0
    assert set(result["value_by_discount"]) == {"0%", "5%", "10%", "15%", "20%", "30%"}
