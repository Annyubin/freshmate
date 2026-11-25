"""Precompute historical discount decisions for the public date picker."""
import gzip
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "model")]
from pilot_date import build, history

DATA = ROOT / "public/data"
SNAPSHOT = DATA / "forecast-dashboard.json"
FORECASTS = DATA / "pilot-history.json.gz"
RAW = ROOT / "model/SCM_Project/data/cache/trans_prod_raw.parquet"
OUTPUT = DATA / "pilot-discounts.json.gz"


def one_date(date):
    result = build(date, SNAPSHOT, FORECASTS, RAW)
    return date, [{"id": item["id"], "dynamicDiscount": item["dynamicDiscount"]}
                  for item in result["items"] if item["dynamicDiscount"] is not None]


def main():
    dates = sorted(history(str(FORECASTS)))
    decisions = {}
    with ProcessPoolExecutor(max_workers=3) as pool:
        for index, (date, items) in enumerate(pool.map(one_date, dates), start=1):
            decisions[date] = items
            if index % 10 == 0 or index == len(dates):
                print(f"{index}/{len(dates)} dates prepared", flush=True)
    with OUTPUT.open("wb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as compressed:
        compressed.write(json.dumps(decisions, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
