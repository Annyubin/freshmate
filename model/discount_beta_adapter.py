"""Adapt the supplied NB2 estimator to existing prepared-history callers."""

import numpy as np
import pandas as pd

from merchant_discount_beta import estimate_discount_betas as estimate_merchant_betas


def estimate_discount_betas(history, targets=None):
    source = history.rename(columns={
        "commodity": "COMMODITY_DESC", "sub_commodity": "SUB_COMMODITY_DESC",
        "quantity": "QUANTITY", "discount_rate": "DISCOUNT_RATE",
    })
    result = estimate_merchant_betas(source)
    if targets is not None:
        requested = pd.MultiIndex.from_tuples(sorted(set(targets)), names=["commodity", "sub_commodity"])
        result = result.set_index(["commodity", "sub_commodity"]).reindex(requested).reset_index()
    result = result.rename(columns={
        "beta": "final_beta", "source": "beta_source", "n": "n_obs",
        "n_discounted": "n_discount", "n_full_price": "n_regular",
        "pooling_weight": "eb_weight",
    })
    result["beta_source"] = result["beta_source"].replace({"sub": "sub_direct", "pooled": "empirical_bayes"}).fillna("unavailable")
    result["source"] = result["beta_source"]
    result["final_beta"] = pd.to_numeric(result["final_beta"], errors="coerce")
    result.loc[~np.isfinite(result["final_beta"]), "beta_source"] = "unavailable"
    return result
