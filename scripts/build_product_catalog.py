"""Publish every bundled dunnhumby model series for read-only browsing."""

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "model/SCM_Project/forecast_share"
OUTPUT = ROOT / "public/data/product-catalog.json"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


def dedupe(catalog):
    """Show each product once: same display name and same kind (group vs product) is one card.

    The model keeps separate series for the same Sub Commodity name under different
    departments/SKUs, which looked like the same product repeated. Values are never
    summed or averaged: the series with the most units sold in the last 30 days is the
    representative (ties: lower id), and the other series ids are kept in `variants`.
    """
    groups = defaultdict(list)
    for entry in catalog:
        groups[(entry["kind"], entry["name"])].append(entry)
    result = []
    for members in groups.values():
        members.sort(key=lambda entry: (-entry["_recentSales"], entry["id"]))
        keep = dict(members[0])
        keep["variants"] = [entry["id"] for entry in members[1:]]
        result.append(keep)
    for entry in result:
        entry.pop("_recentSales", None)
    # Best sellers first: tomorrow's forecast, highest first (missing forecasts last).
    return sorted(result, key=lambda entry: (-(entry["forecast"][0] or -1), entry["name"], entry["kind"]))


def main():
    with (ROOT / "model/results/scm_project/forecast_params.csv").open(encoding="utf-8-sig", newline="") as handle:
        decision_date = next(csv.DictReader(handle))["decision_date"]
    info = {row["series_id"]: row for row in rows(SOURCE / "series_info.csv")}
    future = defaultdict(dict)
    history = defaultdict(list)
    for row in rows(SOURCE / "forecast.csv"):
        key = row["series_id"]
        if key not in info or row["origin_date"] > decision_date:
            continue
        if row["origin_date"] == decision_date:
            future[key][int(row["h"])] = float(row["forecast"])
        if row["h"] == "1":
            history[key].append((row["target_date"], float(row["forecast"]), float(row["actual"])))
    catalog = []
    for key, meta in info.items():
        forecast = future.get(key, {})
        past = history.get(key, [])[-30:]
        actual = sum(value[2] for value in past)
        error = sum(abs(value[2] - value[1]) for value in past)
        catalog.append({
            "id": key,
            "name": meta["path"].rsplit(" > ", 1)[-1],
            "path": meta["path"],
            "category": meta["category"],
            "commodity": meta["commodity"],
            "kind": "group" if meta["type"].lower().startswith("other") else "product",
            "productId": meta["product_id"] if meta["product_id"] not in ("", "nan") else None,
            "forecast": [round(forecast[h], 2) if h in forecast else None for h in range(1, 8)],
            "recentWape": round(100 * error / actual, 1) if actual > 0 else None,
            "recentDays": len(past),
            "_recentSales": actual,
        })
    series_count = len(catalog)
    catalog = dedupe(catalog)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"asOf": decision_date, "seriesCount": series_count, "items": catalog},
                                 ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {len(catalog)} products ({series_count} series) to {OUTPUT}")


if __name__ == "__main__":
    main()
