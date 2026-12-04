"""Create a fictional store upload with a current-stock column (docs/UPLOAD_DATA_RULES.md).

5 dunnhumby-named products, 180 days, one store, discount days mixed in (sales lift (1-d)^-β),
weekend lift, negative-binomial noise, and `stock` on each product's last row:
two generous (discount story), one normal, two short (order story).

Run: python scripts/make_demo_upload_stock.py → sample-data/demo_store_with_stock.csv
"""
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "sample-data" / "demo_store_with_stock.csv"
DISPERSION_SHAPE = 12
DAYS = 180

# item, path group, commodity, daily baseline, price, discount response β, last-day stock
PRODUCTS = (
    ("AVOCADO", "TROPICAL FRUIT", "TROPICAL FRUIT", 18, 1500, 1.6, 110),                   # generous → discount
    ("GREENS", "VEGETABLES - ALL OTHERS", "VEGETABLES - ALL OTHERS", 14, 1200, 1.8, 60),    # generous → discount
    ("ASPARAGUS", "VEGETABLES - ALL OTHERS", "VEGETABLES - ALL OTHERS", 10, 3200, 1.8, 30),  # about normal
    ("APPLES FUJI (BULK&BAG)", "APPLES", "APPLES", 30, 2300, 1.5, 20),                     # short → order
    ("BANANAS", "TROPICAL FRUIT", "TROPICAL FRUIT", 40, 1900, 0.4, 25),                     # short → order
)


def poisson(rng, mean):
    limit, product, count = math.exp(-mean), 1.0, 0
    while True:
        product *= rng.random()
        if product <= limit:
            return count
        count += 1


def negative_binomial(rng, mean):
    return poisson(rng, rng.gammavariate(DISPERSION_SHAPE, mean / DISPERSION_SHAPE))


def main():
    rng = random.Random(20261204)
    start = date(2026, 6, 1)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("date", "store", "item", "quantity", "price", "discount", "traffic", "path", "commodity", "stock"))
        for day in range(DAYS):
            current = start + timedelta(days=day)
            traffic = round(190 + 24 * math.sin(day / 7) + rng.gauss(0, 7))
            for index, (item, group, commodity, baseline, price, beta, stock) in enumerate(PRODUCTS):
                # About 5 discount days in every 4 weeks, staggered by product, rate 10–30%.
                discount = (0.10, 0.20, 0.30, 0.15, 0.20)[index] if (day + index * 4) % 28 in range(4, 9) else 0.0
                weekend = 1.2 if current.weekday() >= 5 else 1.0
                demand = baseline * weekend * (1 - discount) ** (-beta) * (1 + 0.0008 * (traffic - 190))
                quantity = negative_binomial(rng, demand)
                last_stock = stock if day == DAYS - 1 else ""
                writer.writerow((current.isoformat(), "DEMO_STORE_01", item, quantity, price, discount,
                                 traffic, f"PRODUCE > {group} > {item}", commodity, last_stock))
    print(f"Wrote {OUTPUT}: {DAYS * len(PRODUCTS)} rows, {DAYS} days, {len(PRODUCTS)} products")


if __name__ == "__main__":
    main()
