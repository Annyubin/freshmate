"""Optional Favorita item-family check used while exploring external data."""

from pathlib import Path

import pandas as pd


def main():
    items = Path(__file__).resolve().parent / "data/favorita-grocery-sales-forecasting/items.csv/items.csv"
    if not items.is_file():
        raise FileNotFoundError(f"Favorita 원본 items.csv가 필요합니다: {items}")
    frame = pd.read_csv(items)
    print(frame.groupby("family")["perishable"].agg(["count", "mean"])
          .sort_values("mean", ascending=False).to_string())


if __name__ == "__main__":
    main()
