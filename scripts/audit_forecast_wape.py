"""Recalculate the dashboard WAPE from the bundled forecast source.

Usage: python scripts/audit_forecast_wape.py
"""

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "model/SCM_Project/forecast_share"


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


def wape(pairs):
    actual = sum(row[0] for row in pairs)
    return 100 * sum(abs(row[0] - row[1]) for row in pairs) / actual if actual > 0 else None


def main():
    paths = {row["series_id"]: row["path"] for row in read_rows(SOURCE / "series_info.csv")}
    by_path_day = defaultdict(lambda: [0.0, 0.0])
    by_name_day = defaultdict(lambda: [0.0, 0.0])
    for row in read_rows(SOURCE / "forecast.csv"):
        if row["h"] != "1":
            continue
        path = paths[row["series_id"]]
        name = path.rsplit(" > ", 1)[-1]
        actual, forecast = float(row["actual"]), float(row["forecast"])
        for bucket in (by_path_day[(path, row["target_day"])],
                       by_name_day[(name, row["target_day"])]):
            bucket[0] += actual
            bucket[1] += forecast

    def aggregate(day_rows):
        grouped = defaultdict(list)
        for (key, _), pair in day_rows.items():
            grouped[key].append(pair)
        return {key: wape(pairs) for key, pairs in grouped.items()}

    source_wape = aggregate(by_path_day)
    dashboard_wape = aggregate(by_name_day)
    source_metrics = {row["item"]: row for row in read_rows(
        ROOT / "model/results/scm_project/forecast_metrics.csv")}
    dashboard = {row["id"]: row for row in json.loads((
        ROOT / "public/data/forecast-dashboard.json").read_text(encoding="utf-8"))["items"]}
    source_compared = 0
    for path, value in source_wape.items():
        metric = source_metrics.get(path)
        if value is None or metric is None or not metric["wape"]:
            continue
        assert abs(value - float(metric["wape"])) < 1e-6, path
        source_compared += 1
    dashboard_compared = 0
    for name, value in dashboard_wape.items():
        if name not in dashboard:
            continue
        saved = dashboard[name]["wape"]
        assert (value is None and saved is None) or (
            value is not None and saved is not None and abs(value - saved) < 1e-6), name
        dashboard_compared += 1
    print(f"Source path WAPE matched: {source_compared}; dashboard name WAPE matched: {dashboard_compared}")
    print("These are different aggregation levels; neither is the core-series fold mean in the model report.")


if __name__ == "__main__":
    main()
