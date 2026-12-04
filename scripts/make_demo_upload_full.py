"""Create the full demo upload that follows docs/UPLOAD_DATA_RULES.md (sections 1–9).

- 1 store, 5 products whose names are in the shelf-life table (BANANAS via the BANNANA spelling alias)
- 401 days, 2025-11-15 ~ 2026-12-20 → the 7-day forecast (12/21~12/27) contains Christmas,
  and last year's Christmas / New Year / 설날 / 어린이날 / 추석 are in the history
- discount days mixed in (sales lift (1-d)^-β), weekend lift, negative-binomial noise
- holiday demand pattern per product (Korean holidays from model/kr_holidays.py)
- `stock` on each product's last row: two generous (discount story), one normal, two short (order story)

Run: python scripts/make_demo_upload_full.py → sample-data/demo_store_full.csv
"""
import csv
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
from kr_holidays import korean_calendar  # noqa: E402

OUTPUT = ROOT / "sample-data" / "demo_store_full.csv"
START, END = date(2025, 11, 15), date(2026, 12, 20)
DISPERSION_SHAPE = 12

# item, path group, commodity, daily baseline, price, discount response β, last-day stock
PRODUCTS = (
    ("AVOCADO", "TROPICAL FRUIT", "TROPICAL FRUIT", 18, 1500, 1.6, 100),                   # generous → discount
    ("GREENS", "VEGETABLES - ALL OTHERS", "VEGETABLES - ALL OTHERS", 14, 1200, 1.8, 60),    # generous → discount
    ("BLUEBERRIES", "BERRIES", "BERRIES", 12, 4500, 1.5, 80),                               # normal, Christmas item
    ("APPLES FUJI (BULK&BAG)", "APPLES", "APPLES", 30, 2300, 1.5, 20),                     # short → order, 명절 item
    ("BANANAS", "TROPICAL FRUIT", "TROPICAL FRUIT", 40, 1900, 1.2, 25),                     # short → order
)

# Holiday multipliers: (holiday name, offset) → {item: multiplier}; "*" applies to every item.
HOLIDAY = {
    **{("설날", k): {"APPLES FUJI (BULK&BAG)": 2.2} for k in (-3, -2, -1)},
    **{("추석", k): {"APPLES FUJI (BULK&BAG)": 2.2} for k in (-3, -2, -1)},
    **{(name, k): {"*": 0.5} for name in ("설날", "추석") for k in (0, 1)},
    **{("크리스마스", k): {"BLUEBERRIES": 1.9} for k in (-2, -1, 0)},
    ("크리스마스", 1): {"*": 0.8},
    **{("어린이날", k): {"BLUEBERRIES": 1.4, "BANANAS": 1.4} for k in (-2, -1, 0)},
    ("신정", -1): {"*": 1.2},
    ("신정", 0): {"*": 0.7},
}


def poisson(rng, mean):
    limit, product, count = math.exp(-mean), 1.0, 0
    while True:
        product *= rng.random()
        if product <= limit:
            return count
        count += 1


def negative_binomial(rng, mean):
    return poisson(rng, rng.gammavariate(DISPERSION_SHAPE, mean / DISPERSION_SHAPE))


def holiday_factor(item, key):
    if not key or key == "none":
        return 1.0
    name, _, offset = key.rpartition("_")
    rule = HOLIDAY.get((name, int(offset)), {})
    return rule.get(item, rule.get("*", 1.0))


def main():
    rng = random.Random(20261204)
    calendar = korean_calendar(START.isoformat(), END.isoformat())
    keys = {str(row.date)[:10]: row.hol_key for row in calendar.itertuples()}
    days = (END - START).days + 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("date", "store", "item", "quantity", "price", "discount", "traffic", "path", "commodity", "stock"))
        for day in range(days):
            current = START + timedelta(days=day)
            key = keys.get(current.isoformat(), "none")
            traffic = round(190 + 24 * math.sin(day / 7) + rng.gauss(0, 7))
            for index, (item, group, commodity, baseline, price, beta, stock) in enumerate(PRODUCTS):
                # About 5 discount days in every 4 weeks, staggered by product, rate 10–30%.
                discount = (0.10, 0.20, 0.30, 0.15, 0.20)[index] if (day + index * 4) % 28 in range(4, 9) else 0.0
                weekend = 1.2 if current.weekday() >= 5 else 1.0
                demand = (baseline * weekend * (1 - discount) ** (-beta) * (1 + 0.0008 * (traffic - 190))
                          * holiday_factor(item, key))
                quantity = negative_binomial(rng, demand)
                last_stock = stock if day == days - 1 else ""
                writer.writerow((current.isoformat(), "DEMO_STORE_01", item, quantity, price, discount,
                                 traffic, f"PRODUCE > {group} > {item}", commodity, last_stock))
    print(f"Wrote {OUTPUT}: {days * len(PRODUCTS)} rows, {days} days, {len(PRODUCTS)} products")


if __name__ == "__main__":
    main()
