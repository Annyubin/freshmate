"""Create a deterministic, fictional store upload for manual pipeline checks."""

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "sample-data" / "synthetic_store_sales.csv"


# Real store sales vary more than their average (variance > mean). The supplied
# NB2 discount estimator assumes this, so the sample uses gamma-Poisson
# (negative binomial) noise instead of small Gaussian noise.
DISPERSION_SHAPE = 12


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
    rng = random.Random(20261121)
    start = date(2026, 5, 1)
    products = (
        ("APPLES FUJI (BULK&BAG)", "APPLES", 31, 2300),
        ("CARROTS", "CARROTS", 22, 1400),
        ("BANANAS", "BANANAS", 37, 1900),
    )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("date", "store", "item", "quantity", "price", "discount", "traffic", "path", "commodity"))
        for day in range(180):
            current = start + timedelta(days=day)
            traffic = round(190 + 24 * math.sin(day / 7) + rng.gauss(0, 7))
            for index, (item, group, baseline, price) in enumerate(products):
                discount = (0.10, 0.20, 0.15)[index] if (day + index * 3) % 28 in range(4, 9) else 0.0
                weekend = 1.22 if current.weekday() >= 5 else 1.0
                demand = baseline * weekend * (1 + 1.5 * discount) * (1 + 0.0008 * (traffic - 190))
                quantity = negative_binomial(rng, demand)
                writer.writerow((current.isoformat(), "DEMO_STORE_01", item, quantity, price, discount,
                                 traffic, f"PRODUCE > {group} > {item}", group))
    print(f"Wrote {OUTPUT}: 540 rows, 180 days, 3 products")


if __name__ == "__main__":
    main()
