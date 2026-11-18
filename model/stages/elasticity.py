"""Resolve SDP design elasticities for one forecast item.

The current pilot uses documented assumptions. A teammate's estimator can
replace this function while keeping the (primary, conservative, source)
return contract. Evaluation scenarios remain separate in dynamic_discount.py.
"""

import math
from collections.abc import Mapping


def estimate_from_history(history, forecast: Mapping) -> dict[str, float]:
    """Return policy_elasticity and optional conservative value for one item.

    The pilot has no identified price-response estimate. Replace this body
    when observed prices/discounts and sales support a validated estimator.
    `history` is the uploaded item's canonical daily DataFrame; `forecast`
    contains dataset, item, category, q_base and sigma_e.
    """
    return {}


def policy_elasticities(row: Mapping, defaults: tuple[float, float]) -> tuple[float, float, str]:
    primary = row.get("policy_elasticity")
    conservative = row.get("policy_elasticity_conservative")
    if primary is None or str(primary).strip() == "" or str(primary).lower() == "nan":
        if conservative is not None and str(conservative).strip() and str(conservative).lower() != "nan":
            raise ValueError("policy_elasticity_conservative requires policy_elasticity")
        return float(defaults[0]), float(defaults[1]), "pilot_assumption"
    primary = float(primary)
    conservative = (float(conservative) if conservative is not None and str(conservative).strip() and str(conservative).lower() != "nan"
                    else min(primary * 2 / 3, float(defaults[1])))
    if not all(math.isfinite(value) and value > 0 for value in (primary, conservative)):
        raise ValueError("Policy elasticities must be finite positive numbers")
    if conservative >= primary:
        raise ValueError("Conservative policy elasticity must be below primary elasticity")
    return primary, conservative, "provided_estimate"
