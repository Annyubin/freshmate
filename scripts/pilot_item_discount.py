"""Calculate a selected pilot item's historical discount recommendation on demand."""
import json
import sys
from functools import lru_cache
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
from dynamic_discount_pipeline import run_dynamic_discount_pipeline
from recent_discount import demo_recent_discounts
from team_initial_stock import day_of
from final_beta_lookup import beta_table_for
from pilot_date import build as build_pilot_date


COLUMNS = ["DAY", "STORE_ID", "PRODUCT_ID", "QUANTITY", "SALES_VALUE",
           "RETAIL_DISC", "product.COMMODITY_DESC", "product.SUB_COMMODITY_DESC"]
TEXT_COLUMNS = ["product.COMMODITY_DESC", "product.SUB_COMMODITY_DESC"]


@lru_cache(maxsize=256)
def item_commodity(path, name):
    # Read only the two label columns, then the selected commodity's rows, to stay
    # inside the free hosting memory limit (the full table peaked above 512 MB).
    labels = pd.read_parquet(path, columns=TEXT_COLUMNS, read_dictionary=TEXT_COLUMNS,
                             filters=[("product.SUB_COMMODITY_DESC", "==", name)])
    if labels.empty:
        return None
    return str(labels["product.COMMODITY_DESC"].astype(str).value_counts().idxmax())


@lru_cache(maxsize=2)
def commodity_transactions(path, commodity):
    rows = pd.read_parquet(path, columns=COLUMNS, read_dictionary=TEXT_COLUMNS,
                           filters=[("product.COMMODITY_DESC", "==", commodity)])
    rows[TEXT_COLUMNS] = rows[TEXT_COLUMNS].astype(str)
    return rows


@lru_cache(maxsize=256)
def calculate(date, name, snapshot_path, history_path, raw_path):
    snapshot = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    if date == snapshot["items"][0]["decisionDate"]:
        items = snapshot["items"]
    else:
        items = build_pilot_date(date, snapshot_path, history_path, raw_path, False)["items"]
    item = next((row for row in items if row["id"] == name), None)
    if item is None:
        raise ValueError("선택한 날짜에 이 상품의 예측이 없습니다.")
    plan = item.get("simulation") or {}
    if not plan.get("shelfLifeDays"):
        return {"id": name, "date": date, "dynamicDiscount": None,
                "message": "이 날짜에는 유통기한이나 충분한 예측 기간이 없어 할인율을 계산할 수 없습니다."}
    commodity = item_commodity(str(raw_path), name)
    if commodity is None:
        return {"id": name, "date": date, "dynamicDiscount": None,
                "message": "이 상품의 과거 할인 거래 기록이 없습니다."}
    # β comes from the precomputed final table, so no transaction history is loaded.
    history = pd.DataFrame()
    day = day_of(date)   # model DAY 1 = team_initial_stock.DAY_ONE
    future = pd.DataFrame([{"date": day + horizon, "store_id": "ALL_STORES", "product_id": name, "q_base": demand}
                           for horizon, demand in enumerate(item.get("qByH") or [], start=1)])
    stock = pd.DataFrame([{"store_id": "ALL_STORES", "product_id": name,
                           "current_inventory": plan["initialStock"], "remaining_shelf_life": plan["shelfLifeDays"],
                           "price": 1.0, "recent_discount_rate": demo_recent_discounts(day).get(name, 0.0)}])
    metadata = pd.DataFrame([{"product_id": name, "commodity": commodity, "sub_commodity": name,
                              "shelf_life_days": plan["shelfLifeDays"], "cost_rate": plan.get("costRate", 0.6)}])
    beta_table = beta_table_for([(commodity, name)])
    result = run_dynamic_discount_pipeline(history, future, stock, metadata, beta_table=beta_table)
    decision = json.loads(result.to_json(orient="records", force_ascii=False))[0]
    return {"id": name, "date": date, "dynamicDiscount": decision, "message": decision["message"]}
