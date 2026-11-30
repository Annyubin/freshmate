"""Pick the teammate safety factor k once for the demo (history before the first selectable date only).

Run: python scripts/build_team_safety_k.py  → model/results/team_safety_k.json
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
import team_initial_stock as tis  # noqa: E402


def main():
    dates = sorted(json.loads(gzip.open(ROOT / "public/data/pilot-history.json.gz").read()))
    first = dates[0]
    dashboard = json.loads((ROOT / "public/data/forecast-dashboard.json").read_text(encoding="utf-8"))
    lives = {item["id"]: item["simulation"]["shelfLifeDays"] for item in dashboard["items"]
             if item.get("simulation") and item["simulation"].get("shelfLifeDays")}
    open_days, series = tis.demo_series()
    cut = int(np.searchsorted(open_days, tis.day_of(first)))  # strictly before the first selectable date
    names = [name for name in lives if name in series]
    hist = {name: series[name][:cut] for name in names}
    k = tis.select_k(hist, tis.product_table({name: lives[name] for name in names}))
    k.update({"asof": first, "items": len(names), "historyOpenDays": cut})
    tis.K_FILE.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(k, ensure_ascii=False))


if __name__ == "__main__":
    main()
