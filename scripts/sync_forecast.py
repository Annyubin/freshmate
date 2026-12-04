"""Build the dashboard snapshot from the bundled demand-forecast model.

Usage: python scripts/sync_forecast.py [optional model folder]
"""

import csv
import json
import math
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path


HERE = Path(__file__).resolve().parents[1]
SOURCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "model"
OUTPUT = HERE / "public/data/forecast-dashboard.json"
sys.path.insert(0, str(SOURCE))
BETA = 2.0  # freshness decay exponent, same default as the SDP (model_b_sdp.py freshness_beta)
import team_initial_stock as tis
COST = 0.6


ITEMS = []


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def pilot_name(path):
    return path.rsplit(" > ", 1)[-1]


def projected_inventory(curve, initial_stock, shelf_life):
    """할인 전 기본 수요로 초기재고 계획의 잔여량을 그린다."""
    remaining = float(initial_stock)
    values = [round(remaining, 2)]
    full_curve = list(curve) + [curve[-1]] * max(0, shelf_life - len(curve))
    for day, forecast in enumerate(full_curve[:shelf_life], start=1):
        freshness = 1 - ((day - 1) / shelf_life) ** BETA
        expected_sales = forecast * freshness
        remaining = max(0.0, remaining - expected_sales)
        values.append(round(remaining, 2))
    return values


def simulation_inputs(params):
    """상품별 초기재고 계획(팀 초기재고 규칙)을 화면 데이터에 넣는다."""
    result = {}
    rules = sorted(read_rows(HERE / "초기재고/shelf_life_rules.csv"),
                   key=lambda row: int(row["priority"]))
    for name in ITEMS:
        if name in result:
            continue
        parameter = next((row for key, row in params.items() if pilot_name(key) == name), None)
        if not parameter:
            continue
        mapped_life = parameter.get("shelf_life_days")
        rule = next((row for row in rules if re.search(row["pattern"], name, re.IGNORECASE)), None)
        if mapped_life and mapped_life.lower() != "nan":
            life = int(float(mapped_life))
        elif rule:
            life = int(rule["shelf_life_days"])
        else:
            continue
        curve = [float(parameter[f"q_h{h}"]) for h in range(1, 8)]
        result[name] = {"shelfLifeDays": life, "_curve": curve,
                        "inventorySources": {"team_initial_stock"},
                        "discountInventoryPath": None, "discountedSales": None, "costRate": COST,
                        "shelfLifeSource": "catalog" if mapped_life and mapped_life.lower() != "nan" else "initial_stock_rule_assumption"}
    # Teammate initial stock (초기재고/): W-day sales blocks up to the decision date + k·σ.
    decision_date = next(iter(params.values()))["decision_date"]
    plans = tis.demo_plans(decision_date, {name: value["shelfLifeDays"] for name, value in result.items()})
    output = {}
    for name, value in result.items():
        plan = plans.get(name)
        if not plan or plan["initialStock"] <= 0:
            continue
        curve = value.pop("_curve")
        output[name] = {**value, **plan, "inventorySources": sorted(value["inventorySources"]),
                        "baseInventoryPath": projected_inventory(curve, plan["initialStock"], value["shelfLifeDays"])}
    return output


def pilot_stats(daily, item, days):
    forecasts = [daily[(item, day)][0] for day in days]
    actuals = [daily[(item, day)][1] for day in days]
    errors = [actual - forecast for actual, forecast in zip(actuals, forecasts)]
    mean_error = sum(errors) / len(errors)
    return {
        "qBase": sum(forecasts) / len(days),
        "actualMean": sum(actuals) / len(days),
        "sigma": math.sqrt(sum((error - mean_error) ** 2 for error in errors) / (len(errors) - 1)),
        "wape": 100 * sum(abs(error) for error in errors) / sum(actuals) if sum(actuals) > 0 else None,
        "rmse": math.sqrt(sum(error ** 2 for error in errors) / len(errors)),
    }


def main():
    global ITEMS
    params = {row["item"]: row for row in read_rows(SOURCE / "results/scm_project/forecast_params.csv")}
    if not params:
        raise ValueError("Expected forecast parameters")
    ITEMS = sorted({pilot_name(key) for key in params})
    info = {}
    for row in read_rows(SOURCE / "SCM_Project/forecast_share/series_info.csv"):
        item = row["path"].rsplit(" > ", 1)[-1]
        if item in ITEMS:
            info[row["series_id"]] = item

    decision_date = next(iter(params.values()))["decision_date"]
    comparison = defaultdict(list)
    for row in read_rows(SOURCE / "results/scm_project/comparison.csv"):
        if row["e_true"] != "1.5":
            continue
        comparison[row["item"]].append({
            "name": row["policy"], "elasticity": float(row["policy_elasticity"]),
            "profit": float(row["profit_mean"]), "waste": float(row["waste_mean"]),
            "stockout": float(row["stockout_mean"]), "discount": float(row["avg_discount_mean"]),
        })

    daily = defaultdict(lambda: [0.0, 0.0, ""])
    future_quantiles = defaultdict(lambda: {"q50": 0.0, "q90": 0.0, "q95": 0.0,
                                            "actual": 0.0, "date": "", "holiday": ""})
    forecast_path = SOURCE / "SCM_Project/forecast_share/forecast.csv"
    with forecast_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            item = info.get(row["series_id"])
            if item and row["origin_date"] == decision_date:
                quantile = future_quantiles[(item, int(row["h"]))]
                for key in ("q50", "q90", "q95", "actual"):
                    quantile[key] += float(row[key])
                quantile["date"] = row["target_date"]
                quantile["holiday"] = row["holiday_window"] or quantile["holiday"]
            if item and row["h"] == "1":
                values = daily[(item, int(row["target_day"]))]
                values[0] += float(row["forecast"])
                values[1] += float(row["actual"])
                values[2] = row["target_date"]

    if not daily:
        raise ValueError("Expected h=1 daily forecasts")
    simulation_by_item = simulation_inputs(params)
    forecast_by_item = {item: [sum(float(row[f"q_h{h}"]) for row in params.values()
                                   if pilot_name(row["item"]) == item) for h in range(1, 8)]
                        for item in ITEMS}

    first_day = min(day for _, day in daily)
    last_day = max(day for _, day in daily)
    days = range(first_day, last_day + 1)
    first_date = date.fromisoformat(next(values[2] for (name, day), values in daily.items() if day == first_day))
    payload = {
        "source": "SCM_Project forecast_share + results/scm_project",
        "scope": f"2017-10-12–2018-02-28 historical evaluation (display calendar, DAY 1 = 2016-03-23); {len(ITEMS)} subcommodities across source paths",
        "items": [{
            "id": item,
            "category": next((row["category"] for key, row in params.items() if pilot_name(key) == item), ""),
            **pilot_stats(daily, item, days),
            "qBase": forecast_by_item[item][0],
            "qByH": forecast_by_item[item],
            "quantiles": ({key: [round(future_quantiles[(item, h)][key], 3) for h in range(1, 8)]
                           for key in ("q50", "q90", "q95")}
                          if all((item, h) in future_quantiles for h in range(1, 8)) else None),
            "future": ([{"date": future_quantiles[(item, h)]["date"],
                         "actual": round(future_quantiles[(item, h)]["actual"], 3),
                         "holidayWindow": future_quantiles[(item, h)]["holiday"]}
                        for h in range(1, 8)]
                       if all((item, h) in future_quantiles for h in range(1, 8)) else None),
            "decisionDate": decision_date,
            "discountEligible": bool(simulation_by_item.get(item)),
            "shelfLives": [float(row["shelf_life_days_raw"]) for row in params.values()
                           if pilot_name(row["item"]) == item and row["shelf_life_days_raw"]],
            "simulation": simulation_by_item.get(item),
            "daily": [
                {"day": day, "date": (first_date + timedelta(days=day - first_day)).isoformat(),
                 "forecast": round(daily[(item, day)][0], 3) if (item, day) in daily else 0,
                 "actual": round(daily[(item, day)][1], 3) if (item, day) in daily else 0}
                for day in range(first_day, last_day + 1)
            ],
            "policies": comparison.get(item, []),
        } for item in ITEMS],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
