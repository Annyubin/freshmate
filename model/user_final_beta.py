"""Apply the teammate's final β rules (model/beta_final.py) to one store's upload.

- Observations: store × item × day rows that actually sold, with the posted discount
  (same as the final pipeline: zero-sale days are not invented).
- Fit: beta_final.estimate_discount_betas (NB GLM, alpha=1, discount term only (v3),
  direct Sub β only if n≥180, discounted≥30, p<.05, 0<β≤3; otherwise a positive
  Commodity β → stored Commodity prior → 1.0).
- Borrowing (site rule agreed with the team): when the store's own Sub β is not
  used directly and the item matches a dunnhumby demo item, use that item's final
  β instead of a Commodity β fitted on a handful of the store's own products.
"""
import numpy as np
import pandas as pd

import beta_final
from final_beta_lookup import item_betas


def _key(value):
    return beta_final._text(pd.Series([value])).iloc[0]


def user_beta_table(panels, relations, shelf_life_by_item=None):
    """Return rows keyed by the caller's (commodity, sub_commodity) relations."""
    shelf_life_by_item = shelf_life_by_item or {}
    links = item_betas()
    rows = []
    for part in panels:
        item = str(part["item"].iloc[0])
        relation = relations[item]
        observed = part.loc[part["day_observed"] & part["discount_observed"] & part["quantity"].gt(0)]
        if observed.empty:
            continue
        dates = pd.to_datetime(observed["date"])
        start = pd.to_datetime(part["date"]).min()
        discount = observed["discount"].astype(float).clip(0, 0.95)
        rows.append(pd.DataFrame({
            "department": "STORE", "commodity": _key(relation["commodity"]), "sub_commodity": _key(relation["sub_commodity"]),
            "quantity": observed["quantity"].round().astype(int).to_numpy(),
            "discount_rate": discount.to_numpy(), "price_change": -np.log1p(-discount.to_numpy()),
            "weekday": dates.dt.weekday.to_numpy(), "week_no": ((dates - start).dt.days // 7 + 1).to_numpy(),
            "shelf_life_days": float(shelf_life_by_item.get(item, np.nan)),
        }))
    fitted = beta_final.estimate_discount_betas(pd.concat(rows, ignore_index=True)) if rows else pd.DataFrame()
    table = []
    for item, relation in relations.items():
        key = (_key(relation["commodity"]), _key(relation["sub_commodity"]))
        match = fitted.loc[fitted["commodity"].eq(key[0]) & fitted["sub_commodity"].eq(key[1])] if len(fitted) else fitted
        row = match.iloc[0].to_dict() if len(match) else {}
        beta, source = row.get("final_beta"), row.get("beta_source")
        if not row:  # no sales rows with a discount value: fall back like the final rules do
            beta, source = beta_final._safe_commodity_beta(key[0], np.nan)
        link = links.get(relation["sub_commodity"]) or links.get(item)
        if source != "sub_direct" and link is not None and pd.notna(link.final_beta):
            beta, source = float(link.final_beta), "dunnhumby_sub"
        table.append({"commodity": relation["commodity"], "sub_commodity": relation["sub_commodity"],
                      "final_beta": float(beta), "beta_source": source, "source": source,
                      "n_obs": int(row.get("n", 0)), "n_discount": int(row.get("n_discounted", 0)),
                      "raw_sub_beta": row.get("raw_sub_beta"), "sub_p_value": row.get("sub_p_value"),
                      "commodity_beta": row.get("commodity_beta")})
    return pd.DataFrame(table).drop_duplicates(["commodity", "sub_commodity"])
