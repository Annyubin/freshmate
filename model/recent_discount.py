"""Recent discount level behind the demand forecast (demo, dunnhumby).

The final demand model (SCM_Project/finalmodel.py) uses `last_disc_rate` as an input, so its
forecast is "demand if the recent discount level continues". Before the SDP applies its own
discount lift, the pipeline divides that recent lift back out:
    base demand = forecast × (1 − recent discount rate)^β
(see dynamic_discount_pipeline.run_dynamic_discount_pipeline, column `recent_discount_rate`).

`last_disc_rate` (from the teammate): in features_h{h}.parquet, the row with the same series_id and
DAY = target_day. It is fixed at the forecast origin day (the discount rate of the last day the item
sold up to that day, sales-weighted), 0–1, identical for every h of the same origin day. Missing → 0.
"""
from pathlib import Path

import pandas as pd

FEATURES = Path(__file__).resolve().parent / "SCM_Project" / "data" / "cache" / "features_h1.parquet"
MAX_RATE = 0.9


def demo_recent_discounts(origin_day: int) -> dict:
    """Recent discount rate per sub-commodity name for a forecast origin day.

    SDP items are sub-commodity totals of several series, so series rates are combined with a
    weighted mean using each series' recent sales scale (rmean_28) as the weight.
    """
    frame = pd.read_parquet(FEATURES, columns=["DAY", "path", "last_disc_rate", "rmean_28"],
                            filters=[("DAY", "==", int(origin_day) + 1)])   # h = 1 row: target = origin + 1
    if frame.empty:
        return {}
    frame["name"] = frame["path"].astype(str).str.rsplit(" > ", n=1).str[-1]
    frame["rate"] = pd.to_numeric(frame["last_disc_rate"], errors="coerce").fillna(0.0).clip(0.0, MAX_RATE)
    frame["weight"] = pd.to_numeric(frame["rmean_28"], errors="coerce").fillna(0.0).clip(lower=0.0)
    rates = {}
    for name, group in frame.groupby("name"):
        total = float(group["weight"].sum())
        rates[name] = float((group["rate"] * group["weight"]).sum() / total) if total > 0 else float(group["rate"].mean())
    return rates
