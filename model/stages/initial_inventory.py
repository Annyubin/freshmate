"""Resolve initial stock for one forecast item."""

import math
from collections.abc import Mapping


def estimate_from_history(history, forecast: Mapping) -> dict[str, int | str]:
    """Use the teammate's mean of complete W-day sales blocks when W matches the episode.

    Their W=min(shelf life, 7) policy replenishes every W days. Our SDP
    simulator never replenishes within an episode, so a shelf life above seven
    days keeps the existing whole-episode estimate instead. History is already
    a canonical, continuous daily quantity panel in units, ending before the
    forecast origin. Without at least two complete blocks, use the pilot rule.
    """
    life = forecast.get("shelf_life_days")
    if life is None or not math.isfinite(float(life)) or not float(life).is_integer():
        return {}
    life = int(life)
    if life < 1 or life > 7 or history is None or "quantity" not in history:
        return {}
    quantities = history["quantity"].to_numpy(dtype=float)
    if not len(quantities) or not all(math.isfinite(x) and x >= 0 for x in quantities):
        return {}
    first_sales = (quantities > 0).nonzero()[0]
    if not len(first_sales):
        return {}
    quantities = quantities[first_sales[0]:]
    blocks = len(quantities) // life
    if blocks < 2:
        return {}
    # Align complete blocks to the forecast origin, as in initial_stock.py.
    block_sums = quantities[-blocks * life:].reshape(blocks, life).sum(axis=1)
    stock = math.ceil(float(block_sums.mean()) - 1e-9)
    if stock < 1:
        return {}
    return {"initial_stock": stock, "initial_stock_source": "history_block_mean"}


def initial_quantity(row: Mapping, default: int) -> tuple[int, str]:
    supplied = row.get("initial_stock")
    if supplied is None or str(supplied).strip() == "" or str(supplied).lower() == "nan":
        return default, "pilot_safety_stock"
    value = float(supplied)
    if not math.isfinite(value) or value < 1 or not value.is_integer():
        raise ValueError("initial_stock must be a positive whole number")
    source = row.get("initial_stock_source")
    if not isinstance(source, str) or not source.strip():
        source = "provided_estimate"
    return int(value), source
