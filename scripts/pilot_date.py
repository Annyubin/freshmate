"""Build a consistent pilot forecast, stock plan and discount view for one origin."""
import json
import gzip
import zlib
import math
from functools import lru_cache
from pathlib import Path

import pandas as pd

import team_initial_stock as tis
from dynamic_discount_pipeline import run_dynamic_discount_pipeline
from recent_discount import demo_recent_discounts
from final_beta_lookup import beta_table_for

LIVE_ITEMS = {"BANANAS", "CARROTS MINI PEELED", "CUCUMBERS", "ORANGES NAVELS ALL", "POTATOES RUSSET (BULK&BAG)"}


@lru_cache(maxsize=1)
def history(path):
    if str(path).endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            return json.load(stream)
    return json.loads(Path(path).read_text(encoding="utf-8"))


class _DateArchive(dict):
    """date -> zlib-compressed JSON; .get() returns the parsed list (keeps server memory small)."""
    def get(self, date, default=None):
        blob = dict.get(self, date)
        return default if blob is None else json.loads(zlib.decompress(blob))


@lru_cache(maxsize=1)
def discount_archive(path):
    """Per-date discount archive. New format: one "date<TAB>json" line per date (read line by line);
    the old single-JSON format is still accepted."""
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        first = stream.read(1)
        if first == "{":
            return json.loads(first + stream.read())
        archive = _DateArchive()
        for line in (first + stream.readline(), *stream):
            if "\t" in line:
                date, payload = line.rstrip("\n").split("\t", 1)
                dict.__setitem__(archive, date, zlib.compress(payload.encode("utf-8")))
        return archive


def write_discount_archive(path, decisions):
    with open(path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream:
        for date in sorted(decisions):
            stream.write(f"{date}\t{json.dumps(decisions[date], separators=(',', ':'), ensure_ascii=False)}\n".encode("utf-8"))


@lru_cache(maxsize=1)
def raw_history(path):
    raw = pd.read_parquet(path, columns=["DAY", "STORE_ID", "PRODUCT_ID", "QUANTITY", "SALES_VALUE", "RETAIL_DISC", "product.COMMODITY_DESC", "product.SUB_COMMODITY_DESC"])
    choices = raw   # every demo item (was 5 LIVE_ITEMS until 12-04)
    dominant = (choices.groupby(["product.SUB_COMMODITY_DESC", "product.COMMODITY_DESC"]).size()
                .reset_index(name="count").sort_values("count", ascending=False)
                .drop_duplicates("product.SUB_COMMODITY_DESC")
                .set_index("product.SUB_COMMODITY_DESC")["product.COMMODITY_DESC"].to_dict())
    return raw.loc[raw["product.COMMODITY_DESC"].isin(set(dominant.values()))], dominant


@lru_cache(maxsize=2)
def build(date, snapshot_path, history_path, raw_path, include_discount=True):
    dates = history(str(history_path))
    if date not in dates:
        raise ValueError("선택한 날짜의 7일 예측 자료가 없습니다.")
    base = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    rows = dates[date]
    decision_day = None
    future, inventory, metadata = [], [], []
    result_items = []
    # Teammate initial stock for this date: sales history up to `date` only.
    lives = {item["id"]: int(item["simulation"]["shelfLifeDays"]) for item in base["items"]
             if item.get("simulation") and item["simulation"].get("shelfLifeDays")}
    plans = tis.demo_plans(date, lives)
    for original in base["items"]:
        name = original["id"]
        if name not in rows:
            continue
        values = rows[name]
        curve = [round(row["q"], 3) for row in values]
        item = {**original, "decisionDate": date, "qBase": curve[0], "qByH": curve,
                "quantiles": {key: [round(row[key], 3) for row in values] for key in ("q50", "q90", "q95")},
                "future": [{"date": row["date"], "actual": round(row["actual"], 3), "holidayWindow": row["holidayWindow"]} for row in values],
                "policies": [], "dynamicDiscount": None}
        past = [row for row in original.get("daily", []) if row["date"] <= date]
        item["daily"] = past
        if past:
            actual = [float(row["actual"]) for row in past]
            residual = [float(row["actual"]) - float(row["forecast"]) for row in past]
            item["actualMean"] = sum(actual) / len(actual)
            item["wape"] = 100 * sum(abs(value) for value in residual) / sum(actual) if sum(actual) else None
            item["rmse"] = math.sqrt(sum(value * value for value in residual) / len(residual))
            if len(past) >= 7:
                mean = sum(residual) / len(residual)
                item["sigma"] = math.sqrt(sum((value - mean) ** 2 for value in residual) / (len(residual) - 1))
        else:
            item["actualMean"], item["wape"], item["rmse"] = 0, None, 0
        previous = original.get("simulation")
        plan = plans.get(name)
        if len(past) >= 7 and previous and previous.get("shelfLifeDays") and plan and plan["initialStock"] > 0 \
                and (len(curve) == 7 or len(curve) >= int(previous["shelfLifeDays"])):
            life = int(previous["shelfLifeDays"])
            full = curve + [curve[-1]] * max(0, life - len(curve))
            stock = plan["initialStock"]
            remaining = float(stock)
            path = [remaining]
            for index, demand in enumerate(full[:life]):
                remaining = max(0.0, remaining - demand * (1 - (index / life) ** 2))
                path.append(round(remaining, 2))
            item["simulation"] = {**previous, **plan, "baseInventoryPath": path}
            if True:   # all items get a per-date discount (was LIVE_ITEMS only)
                if decision_day is None:
                    decision_day = tis.day_of(date)   # model DAY 1 = tis.DAY_ONE
                for horizon, demand in enumerate(curve, start=1):
                    future.append({"date": decision_day + horizon, "store_id": "ALL_STORES", "product_id": name, "q_base": demand})
                inventory.append({"store_id": "ALL_STORES", "product_id": name, "current_inventory": stock,
                                  "remaining_shelf_life": life, "price": 1.0})
        else:
            item["simulation"] = None
        item["discountEligible"] = bool(item["simulation"])
        result_items.append(item)
    if inventory and include_discount:
        raw, dominant = raw_history(str(raw_path))
        supported = {row["product_id"] for row in inventory if row["product_id"] in dominant}
        future = [row for row in future if row["product_id"] in supported]
        inventory = [row for row in inventory if row["product_id"] in supported]
        metadata = [{"product_id": name, "commodity": dominant[name], "sub_commodity": name,
                     "shelf_life_days": next(row["remaining_shelf_life"] for row in inventory if row["product_id"] == name),
                     "cost_rate": 0.6} for name in supported]
        if inventory:
            recent = demo_recent_discounts(decision_day)
            for row in inventory:
                row["recent_discount_rate"] = recent.get(row["product_id"], 0.0)
            # Teammate's final β table (precomputed by scripts/build_final_beta_table.py).
            beta_table = beta_table_for((row["commodity"], row["sub_commodity"]) for row in metadata)
            discounts = run_dynamic_discount_pipeline(raw, pd.DataFrame(future), pd.DataFrame(inventory),
                                                      pd.DataFrame(metadata), beta_table=beta_table)
            by_name = {row["product_id"]: row for row in json.loads(discounts.to_json(orient="records", force_ascii=False))}
            for item in result_items:
                item["dynamicDiscount"] = by_name.get(item["id"])
    return {"source": base["source"], "scope": base["scope"], "dates": sorted(dates), "items": result_items,
            "comparisonNotice": "이전 날짜의 3가지 할인 가정 비교는 저장돼 있지 않아 표시하지 않습니다."}
