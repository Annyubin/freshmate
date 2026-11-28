"""Look up the teammate's final discount β for demo items (precomputed, no fitting here).

`scripts/build_final_beta_table.py` writes model/results/final_beta_items.csv once
offline; the site only reads it, so the hosted server never runs the 2 GB estimator.
Items missing from the final category table get no β (status beta_unavailable).
"""
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from discount_beta_pipeline import normalize_category

ITEMS = Path(__file__).resolve().parent / "results" / "final_beta_items.csv"


@lru_cache(maxsize=1)
def item_betas(path=str(ITEMS)):
    table = pd.read_csv(path)
    return {str(row.item): row for row in table.itertuples(index=False)}


def beta_table_for(pairs, path=str(ITEMS)):
    """Rows keyed like the SDP pipeline expects: (normalized commodity, normalized item)."""
    links = item_betas(path)
    rows = []
    for commodity, item in dict.fromkeys((str(c), str(i)) for c, i in pairs):
        link = links.get(item)
        beta = float(link.final_beta) if link is not None and pd.notna(link.final_beta) else np.nan
        source = str(link.beta_source) if np.isfinite(beta) else "unavailable"
        rows.append({"commodity": normalize_category(commodity), "sub_commodity": normalize_category(item),
                     "final_beta": beta, "beta_source": source, "source": source,
                     "final_department": getattr(link, "department", None) if link is not None else None,
                     "final_commodity": getattr(link, "commodity", None) if link is not None else None,
                     "final_sub_commodity": getattr(link, "sub_commodity", None) if link is not None else None})
    return pd.DataFrame(rows, columns=["commodity", "sub_commodity", "final_beta", "beta_source", "source",
                                       "final_department", "final_commodity", "final_sub_commodity"])
