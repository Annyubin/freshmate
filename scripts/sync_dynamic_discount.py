"""dunnhumby 과거 사례의 β·SDP 결과를 화면 스냅샷에 연결한다."""

import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "model"))
from dynamic_discount_pipeline import run_dynamic_discount_pipeline
from final_beta_lookup import beta_table_for
from recent_discount import demo_recent_discounts

def main():
    """모의 재고가 있는 모든 상품에 과거 거래 기반 할인 계산을 적용한다."""
    dashboard_path = HERE / "public/data/forecast-dashboard.json"
    dashboard = json.loads(dashboard_path.read_text(encoding="utf-8"))
    params = pd.read_csv(HERE / "model/results/scm_project/forecast_params.csv")
    decision_day = int(params["decision_day"].max())
    raw = pd.read_parquet(HERE / "model/SCM_Project/data/cache/trans_prod_raw.parquet",
                          columns=["DAY", "STORE_ID", "PRODUCT_ID", "QUANTITY", "SALES_VALUE", "RETAIL_DISC",
                                   "product.COMMODITY_DESC", "product.SUB_COMMODITY_DESC"])
    names = {item["id"] for item in dashboard["items"]
             if (item.get("simulation") or {}).get("shelfLifeDays") and item.get("qByH")}
    choices = raw.loc[raw["product.SUB_COMMODITY_DESC"].isin(names)]
    dominant = (choices.groupby(["product.SUB_COMMODITY_DESC", "product.COMMODITY_DESC"]).size()
                .reset_index(name="count").sort_values("count", ascending=False)
                .drop_duplicates("product.SUB_COMMODITY_DESC")
                .set_index("product.SUB_COMMODITY_DESC")["product.COMMODITY_DESC"].to_dict())
    history = raw.loc[raw["product.COMMODITY_DESC"].isin(set(dominant.values()))].copy()
    future, inventory, metadata = [], [], []
    recent = demo_recent_discounts(decision_day)
    for item in dashboard["items"]:
        name, plan = item["id"], item.get("simulation") or {}
        if name not in names or name not in dominant or not plan.get("shelfLifeDays"):
            continue
        for horizon, q in enumerate(item.get("qByH") or [], start=1):
            future.append({"date": decision_day + horizon, "store_id": "ALL_STORES",
                           "product_id": name, "q_base": q})
        inventory.append({"store_id": "ALL_STORES", "product_id": name,
                          "current_inventory": plan["initialStock"],
                          "remaining_shelf_life": plan["shelfLifeDays"], "price": 1.0,
                          "inventory_source": "team_initial_stock_scenario",
                          "recent_discount_rate": recent.get(name, 0.0)})
        metadata.append({"product_id": name, "commodity": dominant[name],
                         "sub_commodity": name, "shelf_life_days": plan["shelfLifeDays"],
                         "cost_rate": plan.get("costRate", 0.6)})
    # Teammate's final β table (precomputed by scripts/build_final_beta_table.py).
    beta_table = beta_table_for((row["commodity"], row["sub_commodity"]) for row in metadata)
    result = run_dynamic_discount_pipeline(history, pd.DataFrame(future),
                                           pd.DataFrame(inventory), pd.DataFrame(metadata), beta_table=beta_table)
    decisions = json.loads(result.to_json(orient="records", force_ascii=False))
    beta_rows = json.loads(result.attrs["beta_table"].to_json(orient="records", force_ascii=False))
    by_name = {row["product_id"]: row for row in decisions}
    for item in dashboard["items"]:
        item["dynamicDiscount"] = by_name.get(item["id"])
    dashboard_path.write_text(json.dumps(dashboard, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (HERE / "public/data/discount-beta-table.json").write_text(
        json.dumps({"source": "Teammate final β v3 (model/beta_final.py, category_shelf_life_v5) precomputed in model/results/final_beta_table.csv",
                    "decisionDay": decision_day, "items": beta_rows}, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(decisions)} dynamic discount decisions; β available for "
          f"{sum(row['status'] == 'ok' for row in decisions)} items.")


if __name__ == "__main__":
    main()
