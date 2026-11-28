"""Precompute the teammate's final discount β table for the dunnhumby demo.

The final estimator needs ~2.3 GB and ~45 s, too much for the hosted server, so
it runs here once and the site only reads the small CSV files it writes:

- model/results/final_beta_table.csv : β per (department, commodity, sub) — the
  estimator's own output (same as model.beta_final.run_beta_pipeline).
- model/results/final_beta_items.csv : one row per raw dunnhumby Sub Commodity
  name (what the demo screens call an item), with its dominant raw department/
  commodity and the matched final β row.

Run: python scripts/build_final_beta_table.py
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
import beta_final  # noqa: E402

RAW = ROOT / "model/SCM_Project/data/cache/trans_prod_raw.parquet"
SHELF = ROOT / "model/SCM_Project/data/category_shelf_life_v5.xlsx"
OUT = ROOT / "model/results"
COLUMNS = ["DAY", "STORE_ID", "PRODUCT_ID", "QUANTITY", "SALES_VALUE", "RETAIL_DISC",
           "product.DEPARTMENT", "product.COMMODITY_DESC", "product.SUB_COMMODITY_DESC"]


def item_links(raw, tables, table):
    """Map each raw Sub Commodity name to the final β row it belongs to."""
    keys = ["product.DEPARTMENT", "product.COMMODITY_DESC", "product.SUB_COMMODITY_DESC"]
    counts = raw.groupby(keys).size().reset_index(name="rows")
    probe = counts.assign(PRODUCT_ID=range(len(counts)))
    # Map every raw combination, then keep the busiest one that the final table covers.
    mapped = beta_final.apply_category_mapping(probe, tables)
    mapped = mapped.sort_values("rows", ascending=False).drop_duplicates("product.SUB_COMMODITY_DESC")
    mapped = mapped.merge(table[["department", "commodity", "sub_commodity", "final_beta", "beta_source"]],
                          on=["department", "commodity", "sub_commodity"], how="left")
    mapped = mapped.drop(columns=["raw_commodity", "raw_sub_commodity"], errors="ignore")
    return mapped.rename(columns={"product.SUB_COMMODITY_DESC": "item",
                                  "product.DEPARTMENT": "raw_department",
                                  "product.COMMODITY_DESC": "raw_commodity"})[
        ["item", "raw_department", "raw_commodity", "department", "commodity", "sub_commodity",
         "final_beta", "beta_source"]].sort_values("item")


def main():
    raw = pd.read_parquet(RAW, columns=COLUMNS)
    tables = beta_final.load_category_tables(SHELF)
    daily = beta_final.build_daily_history(raw, tables)
    table = beta_final.estimate_discount_betas(daily)
    OUT.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT / "final_beta_table.csv", index=False)
    links = item_links(raw, tables, table)
    links.to_csv(OUT / "final_beta_items.csv", index=False)
    print(f"final β rows {len(table)}; linked demo items {links['final_beta'].notna().sum()}/{len(links)}")


if __name__ == "__main__":
    main()
