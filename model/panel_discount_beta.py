"""Estimate pilot discount response from SCM_Project's zero-sales daily panel."""

from functools import lru_cache

import numpy as np
import pandas as pd

from merchant_discount_beta import estimate_discount_betas as estimate_merchant_betas


@lru_cache(maxsize=8)
def estimate_for_date(panel_path, cutoff, commodity=None):
    columns = ["series_id", "DAY", "qty", "disc_rate", "path", "commodity"]
    filters = [("DAY", "<=", cutoff)]
    if commodity is not None:
        # Filter while reading so a single-item request does not load every commodity.
        raw_names = pd.read_parquet(panel_path, columns=["commodity"], read_dictionary=["commodity"])["commodity"].dropna().unique()
        wanted = [c for c in raw_names
                  if str(c).strip().upper().replace("CHEESES", "CHEESE") == commodity]
        filters.append(("commodity", "in", wanted or [commodity]))
    panel = pd.read_parquet(panel_path, columns=columns, filters=filters,
                            read_dictionary=["series_id", "path", "commodity"])
    for name in ("series_id", "path", "commodity"):
        panel[name] = panel[name].astype(object)
    panel = panel.loc[panel["DAY"] <= cutoff].sort_values(["series_id", "DAY"]).copy()
    # SCM_Project has no posted price on zero-sales days. Its forecast pipeline
    # carries the last observed discount forward; use the same explicit proxy.
    panel["DISCOUNT_RATE"] = panel.groupby("series_id")["disc_rate"].ffill().clip(0, 0.9)
    panel = panel.dropna(subset=["qty", "DISCOUNT_RATE", "path", "commodity"])
    panel["COMMODITY_DESC"] = panel["commodity"].astype(str).str.strip().str.upper().replace({"CHEESES": "CHEESE"})
    if commodity is not None:
        panel = panel.loc[panel["COMMODITY_DESC"].eq(commodity)].copy()
    panel["SUB_COMMODITY_DESC"] = panel["path"].str.split(" > ").str[-1].str.strip().str.upper()
    panel["QUANTITY"] = pd.to_numeric(panel["qty"], errors="coerce")
    panel = panel.loc[panel["QUANTITY"].notna() & (panel["QUANTITY"] >= 0) & (panel["QUANTITY"] % 1 == 0)]
    table = estimate_merchant_betas(panel)
    table = table.rename(columns={"beta": "final_beta", "source": "beta_source", "n": "n_obs",
                                  "n_discounted": "n_discount", "n_full_price": "n_regular",
                                  "pooling_weight": "eb_weight"})
    table["beta_source"] = table["beta_source"].replace({"sub": "sub_direct", "pooled": "empirical_bayes"})
    table["source"] = table["beta_source"]
    table["final_beta"] = pd.to_numeric(table["final_beta"], errors="coerce")
    table.loc[~np.isfinite(table["final_beta"]), "beta_source"] = "unavailable"
    table.attrs["discount_on_zero_sale_days"] = "last_observed_proxy"
    return table
