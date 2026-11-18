#!/usr/bin/env python3
"""
공휴일 작업 2단계: 세 데이터에서 '공휴일 배수'를 뽑아 한 표로 정리

[이 파일의 역할 한 줄]
  "추수감사절 전날 우유는 평소의 몇 배 팔리나?" 같은 값을
  trans-prod(직접 관측) · M5(미국 소매 5년) · Favorita(신선 카테고리) 에서 각각 측정해 저장한다.

[공휴일 배수란]
  배수 = 그날 판매량 / 같은 요일 앞뒤 4주 판매량의 중앙값     (holiday_anchor.py 의 '이상도'와 같은 정의)
  공휴일 3일 전(T-3) ~ 1일 후(T+1) 5일 각각에 대해, 여러 해의 값을 로그 평균해 하나의 배수로 만든다.
  비율이라 판매 규모가 다른 데이터끼리 비교·결합할 수 있다.

[데이터별로 하는 일]
  trans-prod : 날짜가 확정됐으므로(holiday_anchor.py) 신선 카테고리(DAIRY/EGGS/DELI/PRODUCE)별로 측정.
               평가 fold 마다 '그 fold 시작 전 데이터만' 써서 따로 계산 → 미래 정보 누수 없음.
               (평가 구간 안의 공휴일은 그 공휴일이 지난 다음 fold 부터 학습에 반영된다)
               데이터 시작 28일(패널 가구 유입 구간)은 제외.
  M5         : 미국 식품(FOODS) 전체, 2011~2016 년 5회 관측. 미국 공휴일 전부 사용 가능.
  Favorita   : 원본 train.csv(2013~2017)를 나눠 읽어 신선 family별 일별 합계를 만든다(첫 실행 5~15분, 이후 캐시).
               에콰도르 데이터라 미국과 공통인 공휴일(크리스마스·새해·부활절)만 사용.

[산출물]
  reports/holiday_calendar_trans.csv  : DAY → 날짜, (공휴일, T-3~T+1 위치)
  reports/holiday_mult_external.csv   : 출처(M5/Favorita) × 카테고리 × 공휴일 × 위치 → 로그배수, 관측 횟수
  reports/holiday_mult_internal.csv   : fold 시작일 × 카테고리 × 공휴일 × 위치 → 로그배수, 관측 횟수
  (콘솔) 주요 공휴일 배수 비교표
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

import evaluate as ev

# ============================== 설정 ==============================
PROJECT_DIR = Path(__file__).resolve().parent
DATA = PROJECT_DIR / "data"
CACHE = DATA / "cache"
REPORT_DIR = PROJECT_DIR / "reports"
M5_SALES = DATA / "sales_train_evaluation.csv" / "sales_train_evaluation.csv"
M5_CAL = DATA / "sales_train_evaluation.csv" / "calendar.csv"
FAV_DIR = DATA / "favorita-grocery-sales-forecasting"
FAV_TRAIN_FULL = FAV_DIR / "train.csv" / "train.csv"
FAV_ITEMS = FAV_DIR / "items.csv" / "items.csv"

MAJOR_HOLIDAYS = ["Thanksgiving", "Christmas", "NewYear", "Easter",
                  "MemorialDay", "IndependenceDay", "LaborDay"]
FAVORITA_COMMON = ["Christmas", "NewYear", "Easter"]       # 미국·에콰도르 공통
OFFSETS = [-3, -2, -1, 0, 1]
EDGE_SKIP = 28
RATIO_CLIP = (0.05, 5.0)
CATEGORIES = ["DAIRY", "EGGS", "DELI", "PRODUCE"]
# ==================================================================


def log(msg: str) -> None:
    print(msg, flush=True)


# ----------------------------------------------------------------------------- 공휴일 규칙
def _nth_weekday(year, month, weekday, n):
    if n > 0:
        d = dt.date(year, month, 1)
        return d + dt.timedelta(days=(weekday - d.weekday()) % 7) + dt.timedelta(weeks=n - 1)
    d = dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - weekday) % 7)


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return dt.date(y, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)


def holidays_of(year: int) -> dict[str, dt.date]:
    return {"Thanksgiving": _nth_weekday(year, 11, 3, 4), "Christmas": dt.date(year, 12, 25),
            "NewYear": dt.date(year, 1, 1), "Easter": _easter(year),
            "MemorialDay": _nth_weekday(year, 5, 0, -1), "IndependenceDay": dt.date(year, 7, 4),
            "LaborDay": _nth_weekday(year, 9, 0, 1)}


def windows(dates: pd.Series, names: list[str]) -> pd.DataFrame:
    """날짜 열 → 각 날짜가 속한 (공휴일, 위치). 겹치면 MAJOR_HOLIDAYS 순서가 앞선 것 우선."""
    lookup = {}
    years = range(min(dates).year - 1, max(dates).year + 2)
    for name in reversed(names):
        for y in years:
            hd = holidays_of(y)[name]
            for off in OFFSETS:
                lookup[hd + dt.timedelta(days=off)] = (name, off)
    rows = [lookup.get(d, (None, np.nan)) for d in dates]
    return pd.DataFrame(rows, columns=["holiday", "offset"], index=dates.index)


# ----------------------------------------------------------------------------- 이상도 → 배수
def anomaly_log_ratio(values: np.ndarray) -> np.ndarray:
    n = len(values)
    out = np.full(n, np.nan)
    for i in range(n):
        nb = [values[j] for k in (1, 2, 3, 4) for j in (i - 7 * k, i + 7 * k)
              if 0 <= j < n and not np.isnan(values[j])]
        if len(nb) >= 3 and np.median(nb) > 0 and not np.isnan(values[i]):
            out[i] = np.log(np.clip(values[i] / np.median(nb), *RATIO_CLIP))
    return out


def multipliers(daily: pd.DataFrame, key: str, names: list[str]) -> pd.DataFrame:
    """daily: [key, date, value] 연속 날짜. → key × 공휴일 × 위치 별 평균 로그배수와 관측 횟수."""
    out = []
    for k, g in daily.groupby(key):
        g = g.sort_values("date").reset_index(drop=True)
        g["logr"] = anomaly_log_ratio(g["value"].to_numpy(float))
        g = pd.concat([g, windows(g["date"], names)], axis=1).dropna(subset=["holiday", "logr"])
        agg = g.groupby(["holiday", "offset"])["logr"].agg(logm="mean", n="size").reset_index()
        agg[key] = k
        out.append(agg)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


# ----------------------------------------------------------------------------- 각 데이터
def trans_calendar() -> pd.DataFrame:
    cand = pd.read_csv(REPORT_DIR / "anchor_candidates.csv").sort_values("corr", ascending=False)
    day1 = pd.to_datetime(cand.iloc[0]["day1"]).date()
    days = pd.Series(range(1, 712))
    cal = pd.DataFrame({"DAY": days, "date": days.map(lambda d: day1 + dt.timedelta(days=d - 1))})
    cal = pd.concat([cal, windows(cal["date"], MAJOR_HOLIDAYS)], axis=1)
    log(f"trans-prod 달력: DAY 1 = {day1:%m-%d} (holiday_anchor.py 결과), 공휴일 구간 날짜 {cal['holiday'].notna().sum()}일")
    return cal


def trans_internal(cal: pd.DataFrame) -> pd.DataFrame:
    p = pd.read_parquet(CACHE / "panel.parquet", columns=["DAY", "commodity", "qty"])
    cmap = pd.read_csv(REPORT_DIR / "category_map.csv")
    p["category"] = p["commodity"].map(dict(zip(cmap["trans_commodity"], cmap["favorita_family"])))
    daily = p.groupby(["category", "DAY"])["qty"].sum(min_count=0).reset_index()   # 공백일(643) = 0
    full = pd.MultiIndex.from_product([CATEGORIES, range(1, 712)], names=["category", "DAY"])
    daily = daily.set_index(["category", "DAY"]).reindex(full, fill_value=0.0).reset_index()
    daily = daily.merge(cal[["DAY", "date"]], on="DAY")
    daily.loc[daily["DAY"] <= EDGE_SKIP, "qty"] = np.nan          # 패널 유입 구간 제외
    out = []
    for c in [s for s, _ in ev.FOLDS]:
        d = daily[daily["DAY"] < c].rename(columns={"qty": "value"})   # fold 시작 전 데이터만
        m = multipliers(d, "category", MAJOR_HOLIDAYS)
        m["cutoff"] = c
        out.append(m)
    return pd.concat(out, ignore_index=True)


def m5_external() -> pd.DataFrame:
    log("[M5] 식품 일별 합계 계산 중...")
    cal = pd.read_csv(M5_CAL, parse_dates=["date"])
    d_cols, tot = None, None
    for chunk in pd.read_csv(M5_SALES, chunksize=5000):
        if d_cols is None:
            d_cols = [c for c in chunk.columns if c.startswith("d_")]
            tot = np.zeros(len(d_cols))
        tot += chunk.loc[chunk["cat_id"] == "FOODS", d_cols].sum().to_numpy()
    dates = cal.set_index("d").loc[d_cols, "date"].dt.date.to_numpy()
    daily = pd.DataFrame({"src": "M5", "date": dates, "value": tot})
    m = multipliers(daily, "src", MAJOR_HOLIDAYS)
    m["category"] = "ALL"
    m["source"] = "M5"
    return m.drop(columns="src")


def favorita_external() -> pd.DataFrame:
    cache = CACHE / "favorita_family_daily.parquet"
    if cache.exists():
        log("[Favorita] 캐시 사용: favorita_family_daily.parquet")
        daily = pd.read_parquet(cache)
    else:
        log("[Favorita] 원본 train.csv 를 나눠 읽는 중... (첫 실행만 5~15분)")
        items = pd.read_csv(FAV_ITEMS)
        items = items[(items["perishable"] == 1) & items["family"].isin(CATEGORIES)][["item_nbr", "family"]]
        parts, n = [], 0
        for chunk in pd.read_csv(FAV_TRAIN_FULL, usecols=["date", "item_nbr", "unit_sales"],
                                 dtype={"item_nbr": "int64", "unit_sales": "float32"}, chunksize=5_000_000):
            n += len(chunk)
            chunk = chunk.merge(items, on="item_nbr", how="inner")
            parts.append(chunk.groupby(["family", "date"], as_index=False)["unit_sales"].sum())
            log(f"    {n:,}행 처리")
        daily = pd.concat(parts).groupby(["family", "date"], as_index=False)["unit_sales"].sum()
        daily.to_parquet(cache, index=False)
    daily["date"] = pd.to_datetime(daily["date"]).dt.date
    # 매장이 쉰 날(행 자체가 없음)은 0으로 채워 연속 날짜로 만든다
    rng = pd.date_range(min(daily["date"]), max(daily["date"])).date
    full = pd.MultiIndex.from_product([sorted(daily["family"].unique()), rng], names=["family", "date"])
    daily = daily.set_index(["family", "date"])["unit_sales"].reindex(full, fill_value=0.0).reset_index()
    daily = daily.rename(columns={"unit_sales": "value"})
    m = multipliers(daily, "family", FAVORITA_COMMON).rename(columns={"family": "category"})
    m["source"] = "Favorita"
    return m


# ----------------------------------------------------------------------------- main
def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    cal = trans_calendar()
    cal.to_csv(REPORT_DIR / "holiday_calendar_trans.csv", index=False, encoding="utf-8-sig")

    internal = trans_internal(cal)
    internal.to_csv(REPORT_DIR / "holiday_mult_internal.csv", index=False, encoding="utf-8-sig")
    ext = pd.concat([m5_external(), favorita_external()], ignore_index=True)
    ext.to_csv(REPORT_DIR / "holiday_mult_external.csv", index=False, encoding="utf-8-sig")

    # 비교표: 평가 시작 시점(가장 이른 fold) 기준 내부값 vs M5 vs Favorita, 배수(= exp(로그배수))
    i0 = internal[internal["cutoff"] == ev.FOLDS[0][0]]
    show = []
    for cat in CATEGORIES:
        for hol in ["Thanksgiving", "Christmas", "NewYear"]:
            for off in OFFSETS:
                row = {"category": cat, "holiday": hol, "offset": off}
                a = i0[(i0["category"] == cat) & (i0["holiday"] == hol) & (i0["offset"] == off)]
                row["trans(내부)"] = np.exp(a["logm"].iloc[0]) if len(a) else np.nan
                row["내부 관측수"] = int(a["n"].iloc[0]) if len(a) else 0
                b = ext[(ext["source"] == "M5") & (ext["holiday"] == hol) & (ext["offset"] == off)]
                row["M5"] = np.exp(b["logm"].iloc[0]) if len(b) else np.nan
                f = ext[(ext["source"] == "Favorita") & (ext["category"] == cat) & (ext["holiday"] == hol) & (ext["offset"] == off)]
                row["Favorita"] = np.exp(f["logm"].iloc[0]) if len(f) else np.nan
                show.append(row)
    show = pd.DataFrame(show).round(2)
    log("\n[주요 공휴일 배수 비교] (1.00 = 평소, 내부값은 평가 시작 전 데이터만 사용)")
    for cat in CATEGORIES:
        log(f"\n- {cat}")
        log(show[show["category"] == cat].drop(columns="category").to_string(index=False))
    log("\n완료! reports/holiday_calendar_trans.csv, holiday_mult_internal.csv, holiday_mult_external.csv")


if __name__ == "__main__":
    main()