"""Korean public-holiday calendar for store uploads (the dunnhumby demo uses its own US calendar).

Same idea as the demo calendar (model/SCM_Project/reports/holiday_calendar_trans.csv):
each day near a holiday gets a key "<holiday>_<offset>" for the demand model and a label
"<holiday> T<offset>" for the screens (shown as D-3 … D-day … D+1).

- Major shopping holidays get a window around the main day:
  설날·추석 D-3…D+1, 크리스마스 D-3…D+1, 어린이날 D-3…D+0, 신정 D-2…D+0
- Other public holidays (삼일절, 광복절, 대체 휴일 …) mark the day itself only (D-day)
- Lunar dates (설날·추석) and substitute holidays come from the `holidays` package (KR).
  If the package is missing, the calendar is empty and the upload runs without holiday features.
"""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

import pandas as pd

# main-day name in the `holidays` KR calendar (language="ko") → (display name, first offset, last offset)
MAJOR = {
    "설날": ("설날", -3, 1),
    "추석": ("추석", -3, 1),
    "기독탄신일": ("크리스마스", -3, 1),
    "어린이날": ("어린이날", -3, 0),
    "신정연휴": ("신정", -2, 0),
    "신정": ("신정", -2, 0),
}
SKIP_WORDS = ("전날", "다음날")          # already inside the 설날·추석 windows


def _clean(name: str) -> list[str]:
    return [part.strip() for part in str(name).split(";") if part.strip()]


@lru_cache(maxsize=16)
def _year(year: int) -> tuple:
    try:
        import holidays
    except ImportError:
        return ()
    days = {}
    for day, raw_name in holidays.KR(years=[year], language="ko").items():
        for name in _clean(raw_name):
            major = MAJOR.get(name)
            if major:
                display, first, last = major
                for offset in range(first, last + 1):
                    target = day + timedelta(days=offset)
                    _put(days, target, display, offset, priority=0)
            elif not any(word in name for word in SKIP_WORDS):
                display = name.replace(" 대체 휴일", " 대체공휴일")
                _put(days, day, display, 0, priority=1)
    return tuple(sorted(days.items()))


def _put(days: dict, target: date, name: str, offset: int, priority: int):
    """Keep one holiday per day: major holidays first, then the one closest to its main day."""
    current = days.get(target)
    rank = (priority, abs(offset))
    if current is None or rank < current[2]:
        days[target] = (name, offset, rank)


def korean_calendar(start, end) -> pd.DataFrame:
    """Days from start to end (inclusive) that carry a holiday key: columns date, hol_key, label."""
    start, end = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    rows = []
    for year in range(start.year - 1, end.year + 2):        # windows can cross the new year
        for day, (name, offset, _rank) in _year(year):
            if start <= day <= end:
                rows.append({"date": pd.Timestamp(day), "hol_key": f"{name}_{offset}",
                             "label": f"{name} T{offset:+d}"})
    frame = pd.DataFrame(rows, columns=["date", "hol_key", "label"])
    return frame.drop_duplicates("date").sort_values("date").reset_index(drop=True)


def available() -> bool:
    return bool(_year(date.today().year))


def label_for(day) -> str:
    """Screen label for one day ("" when it is not near a holiday)."""
    target = pd.Timestamp(day).date()
    for found, (name, offset, _rank) in _year(target.year):
        if found == target:
            return f"{name} T{offset:+d}"
    for found, (name, offset, _rank) in _year(target.year + 1):   # 설날 window can start in late Dec? (safety)
        if found == target:
            return f"{name} T{offset:+d}"
    return ""
