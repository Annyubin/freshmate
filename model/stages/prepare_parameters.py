"""Join teammate estimates to the simulator's stable per-item CSV contract."""

from collections.abc import Mapping

import pandas as pd

from stages import elasticity, initial_inventory


OPTIONAL_COLUMNS = ("policy_elasticity", "policy_elasticity_conservative", "initial_stock", "initial_stock_source")
REQUIRED = {"dataset", "item", "category", "q_base", "sigma_e"}


def enrich_parameters(params: pd.DataFrame, daily_panels: list[pd.DataFrame]) -> pd.DataFrame:
    """Pass each uploaded series' history to teammate stages before simulation.

    Default stages emit no estimates, preserving the pilot assumptions. Stage
    modules may return only their documented columns; the simulator validates values.
    """
    if missing := REQUIRED - set(params.columns):
        raise ValueError(f"Forecast parameters are missing: {sorted(missing)}")
    histories = {f"{part['store'].iloc[0]} / {part['item'].iloc[0]}": part.copy()
                 for part in daily_panels}
    enriched = []
    for row in params.to_dict(orient="records"):
        history = histories.get(str(row["item"]))
        if history is None:
            raise ValueError(f"No uploaded history for {row['item']}")
        merged = row.copy()
        for stage, allowed in (
            (elasticity.estimate_from_history, {"policy_elasticity", "policy_elasticity_conservative"}),
            (initial_inventory.estimate_from_history, {"initial_stock", "initial_stock_source"}),
        ):
            estimates = stage(history, merged.copy())
            if not isinstance(estimates, Mapping) or set(estimates) - allowed:
                raise ValueError(f"{stage.__module__} returned unsupported parameter fields")
            merged.update(estimates)
        enriched.append(merged)
    return pd.DataFrame(enriched, columns=list(dict.fromkeys([*params.columns, *OPTIONAL_COLUMNS])))
