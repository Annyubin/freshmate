"""Estimate discount elasticity from merchant SKU/store/period observations.

Input must include zero-sales periods when the item was available.
Use one row per SKU/store/period and supply the actual posted discount
as a fraction in [0, 1), including for zero-sales periods.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tools.sm_exceptions import PerfectSeparationError


@dataclass
class Fit:
    beta: float = np.nan
    p_value: float = np.nan

    @property
    def in_range(self):
        return 0 <= self.beta <= 3


def _fit(group):
    y = group["_quantity"]
    x = group["_price_change"]
    if len(group) < 3 or x.nunique() < 2 or y.sum() == 0:
        return Fit()

    try:
        result = sm.NegativeBinomial(
            y, sm.add_constant(x), loglike_method="nb2"
        ).fit(disp=False, maxiter=200)
    except (ValueError, np.linalg.LinAlgError, PerfectSeparationError):
        return Fit()

    beta = result.params["_price_change"]
    p_value = result.pvalues["_price_change"]
    if not result.mle_retvals["converged"] or not np.isfinite([beta, p_value]).all():
        return Fit()
    return Fit(float(beta), float(p_value))


def estimate_discount_betas(
    data,
    *,
    commodity_col="COMMODITY_DESC",
    sub_col="SUB_COMMODITY_DESC",
    quantity_col="QUANTITY",
    discount_col="DISCOUNT_RATE",
    pooling_strength=180.0,
):
    """Return one result per (Commodity, Sub Commodity).

    NB2 uses log(E[quantity]) = intercept + beta * [-log(1-discount)].
    Partial pooling uses w = n / (n + pooling_strength).
    Unusable parent estimates leave beta missing.
    """
    if not np.isfinite(pooling_strength) or pooling_strength <= 0:
        raise ValueError("pooling_strength must be positive and finite")

    frame = data[[commodity_col, sub_col, quantity_col, discount_col]].copy()
    frame.columns = ["commodity", "sub_commodity", "_quantity", "_discount"]
    frame = frame.reset_index(drop=True)
    for col in ("_quantity", "_discount"):
        frame[col] = pd.to_numeric(frame[col], errors="raise").astype(float)
    y, d = frame["_quantity"], frame["_discount"]
    if (
        frame[["commodity", "sub_commodity"]].isna().any().any()
        or not np.isfinite(y).all()
        or not np.isfinite(d).all()
        or ((y < 0) | (y % 1 != 0)).any()
        or ((d < 0) | (d >= 1)).any()
    ):
        raise ValueError("Provide category labels, integer counts >= 0 and discounts in [0, 1)")

    frame["_price_change"] = -np.log1p(-d)
    parents = {
        name: _fit(group)
        for name, group in frame.groupby("commodity", sort=False)
    }
    rows = []
    for (commodity, sub), group in frame.groupby(
        ["commodity", "sub_commodity"], sort=False
    ):
        n = len(group)
        discounted = int(group["_discount"].gt(0).sum())
        full_price = n - discounted
        parent = parents[commodity]
        raw = _fit(group)
        beta = parent.beta if parent.in_range else np.nan
        source = "commodity" if parent.in_range else "unavailable"
        weight = np.nan

        if n >= 180 and discounted >= 30:
            if raw.p_value < 0.05 and raw.in_range:
                beta, source = raw.beta, "sub"
        elif n >= 20 and discounted >= 3 and full_price >= 3:
            if parent.in_range and np.isfinite(raw.beta):
                candidate_weight = n / (n + pooling_strength)
                pooled = candidate_weight * raw.beta + (1 - candidate_weight) * parent.beta
                if 0 <= pooled <= 3:
                    beta, source, weight = pooled, "pooled", candidate_weight

        rows.append((commodity, sub, n, discounted, full_price, raw.beta,
                     raw.p_value, parent.beta, weight, beta, source))

    return pd.DataFrame(rows, columns=[
        "commodity", "sub_commodity", "n", "n_discounted", "n_full_price",
        "raw_sub_beta", "sub_p_value", "commodity_beta", "pooling_weight",
        "beta", "source",
    ])


def elasticity_for_sdp(results, commodity, sub_commodity):
    """Retrieve beta for the SKU's category pair or raise if unavailable."""
    match = results.loc[
        results["commodity"].eq(commodity)
        & results["sub_commodity"].eq(sub_commodity), "beta"
    ]
    if len(match) != 1 or not np.isfinite(match.iloc[0]):
        raise ValueError(f"No usable elasticity for {(commodity, sub_commodity)!r}")
    return float(match.iloc[0])
