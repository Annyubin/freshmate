"""Conservative SUB_COMMODITY shelf-life lookup for the dunnhumby pilot.

The workbook's `유통기한(일)` is the authoritative column. The SDP uses
whole daily steps, so fractional values are conservatively floored while
the source value is retained for audit. Repeated SUB_COMMODITY names use
their smallest recorded nonblank value. Missing values stay missing.
"""

import math
from pathlib import Path

import pandas as pd


WORKBOOK = Path(__file__).resolve().parent / "SCM_Project/data/category_shelf_life_v4.xlsx"
SHEET = "category 재분류"
KEY_COLUMN = "SUB_COMMODITY"
VALUE_COLUMN = "유통기한(일)"


def load_shelf_life(path: Path = WORKBOOK) -> dict[str, tuple[float | None, int | None]]:
    table = pd.read_excel(path, sheet_name=SHEET, usecols=[KEY_COLUMN, VALUE_COLUMN])
    if table[KEY_COLUMN].isna().any():
        raise ValueError("유통기한 표의 SUB_COMMODITY가 비어 있습니다.")
    values: dict[str, list[float]] = {}
    for subcommodity, raw in table.itertuples(index=False, name=None):
        key = str(subcommodity).strip().casefold()
        if not key:
            raise ValueError("유통기한 표의 SUB_COMMODITY가 비어 있습니다.")
        values.setdefault(key, [])
        if pd.isna(raw):
            continue
        value = float(raw)
        if not math.isfinite(value) or value < 1:
            raise ValueError(f"유통기한(일)은 1 이상의 유한한 값이어야 합니다: {subcommodity}")
        values[key].append(value)
    result = {}
    for key, candidates in values.items():
        raw = min(candidates) if candidates else None
        result[key] = (raw, math.floor(raw) if raw is not None else None)
    return result


def lookup(path: str, mapping: dict[str, tuple[float | None, int | None]]) -> tuple[float | None, int | None]:
    subcommodity = str(path).rsplit(" > ", 1)[-1].strip().casefold()
    return mapping.get(subcommodity, (None, None))
