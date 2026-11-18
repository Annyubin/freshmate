"""Expand 1–7 day forecasts into the daily horizon used by the SDP."""

import numpy as np


def expand_forecast(q_base, shelf_life: int) -> np.ndarray:
    if shelf_life < 1:
        raise ValueError("shelf_life must be positive")
    if np.isscalar(q_base):
        values = np.array([float(q_base)], dtype=float)
        if not np.isfinite(values).all() or (values < 0).any():
            raise ValueError("Daily forecasts must be finite and nonnegative")
        return np.repeat(values, shelf_life)
    values = np.asarray(q_base, dtype=float).reshape(-1)
    if len(values) < min(shelf_life, 7):
        raise ValueError("Expected one forecast for each available day up to h=7")
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Daily forecasts must be finite and nonnegative")
    if len(values) >= shelf_life:
        return values[:shelf_life]
    return np.pad(values, (0, shelf_life - len(values)), mode="edge")
