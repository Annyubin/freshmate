#!/usr/bin/env python3
"""
공휴일 작업 1단계: trans-prod 에 실제 날짜를 붙일 수 있는지 검증

[아이디어]
 trans-prod 에는 날짜가 없고 DAY(1~711)만 있다. 요일은 이미 추정했다(DAY 1 = 수요일).
 미국 공휴일은 매장 방문에 뚜렷한 흔적을 남긴다 (크리스마스 휴무, 추수감사절 전날 급증 등).
 → "DAY 1 이 몇 년 몇 월 며칠이라면, 공휴일 흔적이 미국 실제 패턴과 가장 잘 맞는가"를
   가능한 모든 수요일에 대해 시험한다.

[방법]
 1) 이상도(ratio) = 그날 값 / 같은 요일 앞뒤 4주의 중앙값.  1보다 작으면 평소보다 적고, 크면 많다.
    trans-prod: 하루 방문 가구 수(전체 상품 기준)와 신선 판매량 두 가지로 계산 (데이터 공백일 643 = 0)
 2) 미국 공휴일의 '정답 패턴'은 M5(미국 소매, 2011~2016)에서 실제로 측정:
    공휴일 2일 전 ~ 1일 후의 이상도를 공휴일별로 평균 → 예: 크리스마스 당일 ≈ 0, 추수감사절 전날 > 1
 3) DAY 1 후보(1995~2020년의 모든 수요일)마다 trans-prod 의 공휴일 위치 이상도와 M5 패턴의 상관계수 계산
 4) 1위 후보가 2위보다 확실히 높은지, 크리스마스를 빼도 1위가 유지되는지 확인 (가장 강한 신호에만 의존하지 않는지)

 미국 공휴일 날짜는 규칙으로 계산(예: 추수감사절 = 11월 넷째 목요일)하며,
 시작 시 M5 calendar 의 2011~2016 실제 날짜와 일치하는지 자체 검사한다.

[산출물]
 reports/anchor_candidates.csv  : DAY 1 후보별 점수 (상위)
 reports/anchor_holiday_check.csv: 1위 후보 기준 공휴일별 trans-prod vs M5 이상도 비교
 reports/trans_anomalies.csv    : trans-prod 에서 평소와 가장 달랐던 날들 (1위 후보 날짜 표시)
 reports/trans_calendar.csv     : 1위 후보 기준 DAY → 날짜·요일·공휴일 대응표 (검증 통과 시 다음 단계에서 사용)
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

# ============================== 설정 ==============================
PROJECT_DIR = Path(__file__).resolve().parent
DATA = PROJECT_DIR / "data"
M5_SALES = DATA / "sales_train_evaluation.csv" / "sales_train_evaluation.csv"
M5_CAL = DATA / "sales_train_evaluation.csv" / "calendar.csv"
PANEL = DATA / "cache" / "panel.parquet"
REPORT_DIR = PROJECT_DIR / "reports"

CANDIDATE_YEARS = (1995, 2020)      # DAY 1 후보 탐색 범위
OFFSETS = [-2, -1, 0, 1]            # 공휴일 기준 며칠 전/후까지 볼지
RATIO_CLIP = (0.05, 5.0)
TOP_SHOW = 10
EDGE_SKIP = 28                      # 데이터 시작 직후 N일은 점수 계산에서 제외 (패널 가구 유입으로 판매가 낮게 출발)
# M5 calendar 와 이름을 맞춘 미국 공휴일 (날짜가 규칙으로 정해지는 것만)
HOLIDAYS = ["NewYear", "MartinLutherKingDay", "ValentinesDay", "PresidentsDay", "StPatricksDay",
            "Easter", "Cinco De Mayo", "Mother's day", "MemorialDay", "Father's day",
            "IndependenceDay", "LaborDay", "ColumbusDay", "Halloween", "VeteransDay",
            "Thanksgiving", "Christmas"]
WEEKDAYS_KO = ["월", "화", "수", "목", "금", "토", "일"]
# ==================================================================


def log(msg: str) -> None:
    print(msg, flush=True)


# ----------------------------------------------------------------------------- 미국 공휴일 규칙
def nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    """n번째 weekday(월=0). n=-1 이면 마지막."""
    if n > 0:
        d = dt.date(year, month, 1)
        d += dt.timedelta(days=(weekday - d.weekday()) % 7)
        return d + dt.timedelta(weeks=n - 1)
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    d = nxt - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - weekday) % 7)


def easter(year: int) -> dt.date:
    """서방 교회 부활절 (Anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(year, month, day)


def us_holidays(year: int) -> dict[str, dt.date]:
    return {
        "NewYear": dt.date(year, 1, 1),
        "MartinLutherKingDay": nth_weekday(year, 1, 0, 3),
        "ValentinesDay": dt.date(year, 2, 14),
        "PresidentsDay": nth_weekday(year, 2, 0, 3),
        "StPatricksDay": dt.date(year, 3, 17),
        "Easter": easter(year),
        "Cinco De Mayo": dt.date(year, 5, 5),
        "Mother's day": nth_weekday(year, 5, 6, 2),
        "MemorialDay": nth_weekday(year, 5, 0, -1),
        "Father's day": nth_weekday(year, 6, 6, 3),
        "IndependenceDay": dt.date(year, 7, 4),
        "LaborDay": nth_weekday(year, 9, 0, 1),
        "ColumbusDay": nth_weekday(year, 10, 0, 2),
        "Halloween": dt.date(year, 10, 31),
        "VeteransDay": dt.date(year, 11, 11),
        "Thanksgiving": nth_weekday(year, 11, 3, 4),
        "Christmas": dt.date(year, 12, 25),
    }


def check_rules_against_m5(cal: pd.DataFrame) -> None:
    ev = pd.concat([cal[["date", "event_name_1"]].rename(columns={"event_name_1": "n"}),
                    cal[["date", "event_name_2"]].rename(columns={"event_name_2": "n"})]).dropna()
    ev = ev[ev["n"].isin(HOLIDAYS)]
    bad = [(r.n, r.date.date()) for r in ev.itertuples() if us_holidays(r.date.year)[r.n] != r.date.date()]
    if bad:
        log(f"⚠️ 공휴일 규칙이 M5 calendar 와 다른 날짜 {len(bad)}건 (예: {bad[:3]})")
    else:
        log(f"공휴일 규칙 자체 검사: M5 calendar 의 {len(ev)}개 공휴일 날짜와 모두 일치")


# ----------------------------------------------------------------------------- 이상도
def anomaly_ratio(values: np.ndarray) -> np.ndarray:
    """같은 요일 앞뒤 4주(±7,14,21,28일) 중앙값 대비 비율."""
    n = len(values)
    out = np.full(n, np.nan)
    for i in range(n):
        nb = [values[j] for k in (1, 2, 3, 4) for j in (i - 7 * k, i + 7 * k) if 0 <= j < n and not np.isnan(values[j])]
        if len(nb) >= 3 and np.median(nb) > 0:
            out[i] = values[i] / np.median(nb)
    return out


def m5_signature() -> pd.DataFrame:
    log("[M5] 미국 공휴일 패턴 측정 중...")
    cal = pd.read_csv(M5_CAL, parse_dates=["date"])
    check_rules_against_m5(cal)
    d_cols, tot = None, None
    for chunk in pd.read_csv(M5_SALES, chunksize=5000):
        if d_cols is None:
            d_cols = [c for c in chunk.columns if c.startswith("d_")]
            tot = np.zeros(len(d_cols))
        tot += chunk.loc[chunk["cat_id"] == "FOODS", d_cols].sum().to_numpy()
    dates = cal.set_index("d").loc[d_cols, "date"].dt.date.to_numpy()
    ratio = anomaly_ratio(tot.astype(float))
    pos = {d: i for i, d in enumerate(dates)}
    rows = []
    for y in range(dates[0].year, dates[-1].year + 1):
        for name, hd in us_holidays(y).items():
            for off in OFFSETS:
                i = pos.get(hd + dt.timedelta(days=off))
                if i is not None and not np.isnan(ratio[i]):
                    rows.append({"holiday": name, "offset": off, "ratio": ratio[i]})
    sig = pd.DataFrame(rows)
    sig["logr"] = np.log(sig["ratio"].clip(*RATIO_CLIP))
    sig = sig.groupby(["holiday", "offset"]).agg(m5_logr=("logr", "mean"), m5_n=("logr", "size")).reset_index()
    sig["m5_ratio"] = np.exp(sig["m5_logr"])
    return sig


# ----------------------------------------------------------------------------- trans-prod
def trans_series() -> tuple[pd.DataFrame, int]:
    p = pd.read_parquet(PANEL, columns=["DAY", "qty", "traffic"])
    days = np.arange(1, int(p["DAY"].max()) + 1)
    daily = p.groupby("DAY").agg(traffic=("traffic", "first"), fresh_qty=("qty", "sum")).reindex(days)
    gap = daily["traffic"].isna()
    daily.loc[gap, ["traffic", "fresh_qty"]] = 0.0     # 데이터 전체에 거래가 없는 날 = 0 (휴무 가능성)
    daily["r_traffic"] = anomaly_ratio(daily["traffic"].to_numpy(float))
    daily["r_fresh"] = anomaly_ratio(daily["fresh_qty"].to_numpy(float))
    ph = pd.read_csv(REPORT_DIR / "weekday_phase_trans.csv")
    phase = int(ph.sort_values("M5 상관", ascending=False).iloc[0]["shift"])   # DAY 1 의 요일(월=0)
    log(f"trans-prod: DAY 1~{days[-1]}, 거래 없는 날 {list(daily.index[gap])}, 요일 위상 DAY 1 = {WEEKDAYS_KO[phase]}요일")
    return daily.reset_index().rename(columns={"index": "DAY"}), phase


def holiday_days(day1: dt.date, n_days: int) -> list[tuple[str, int, int]]:
    """DAY 1 = day1 일 때, 기간 안에 들어오는 (공휴일, offset, DAY) 목록."""
    last = day1 + dt.timedelta(days=n_days - 1)
    out = []
    for y in range(day1.year, last.year + 1):
        for name, hd in us_holidays(y).items():
            for off in OFFSETS:
                d = hd + dt.timedelta(days=off)
                if day1 <= d <= last:
                    out.append((name, off, (d - day1).days + 1))
    return out


def score_candidates(daily: pd.DataFrame, phase: int, sig: pd.DataFrame) -> pd.DataFrame:
    sig_map = sig.set_index(["holiday", "offset"])["m5_logr"].to_dict()
    lr = np.log(daily.set_index("DAY")["r_traffic"].clip(*RATIO_CLIP))
    n_days = len(daily)
    start = dt.date(CANDIDATE_YEARS[0], 1, 1)
    start += dt.timedelta(days=(phase - start.weekday()) % 7)        # 요일 위상과 맞는 첫 후보
    end = dt.date(CANDIDATE_YEARS[1], 12, 31)
    rows = []
    d = start
    while d <= end:
        hs = holiday_days(d, n_days)
        x, y, xc, yc = [], [], [], []
        for name, off, day in hs:
            if day > EDGE_SKIP and (name, off) in sig_map and not np.isnan(lr.get(day, np.nan)):
                x.append(lr[day]); y.append(sig_map[(name, off)])
                if name != "Christmas":
                    xc.append(lr[day]); yc.append(sig_map[(name, off)])
        rows.append({"day1": d, "corr": np.corrcoef(x, y)[0, 1] if len(x) > 5 else np.nan,
                     "corr_no_xmas": np.corrcoef(xc, yc)[0, 1] if len(xc) > 5 else np.nan, "n_points": len(x)})
        d += dt.timedelta(days=7)
    res = pd.DataFrame(rows).sort_values("corr", ascending=False).reset_index(drop=True)
    res["DAY1_월일"] = res["day1"].map(lambda z: z.strftime("%m-%d"))
    return res


# ----------------------------------------------------------------------------- main
def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    sig = m5_signature()
    daily, phase = trans_series()
    log(f"\n[DAY 1 후보 탐색] {CANDIDATE_YEARS[0]}~{CANDIDATE_YEARS[1]}년의 {WEEKDAYS_KO[phase]}요일 전체 (DAY 1~{EDGE_SKIP} 은 점수에서 제외)")
    res = score_candidates(daily, phase, sig)
    res.to_csv(REPORT_DIR / "anchor_candidates.csv", index=False, encoding="utf-8-sig")

    best = res.iloc[0]
    log(res.head(TOP_SHOW)[["day1", "DAY1_월일", "corr", "corr_no_xmas", "n_points"]].round(3).to_string(index=False))
    # 같은 월·일에서 시작하는 다른 연도는 공휴일 배치가 거의 같다(부활절만 다름) → '월·일' 단위로 판별력 평가
    by_md = res.groupby("DAY1_월일")["corr"].max().sort_values(ascending=False)
    gap = by_md.iloc[0] - by_md.iloc[1]
    same_md = res[res["DAY1_월일"] == best["DAY1_월일"]].head(5)
    rank_nx = int((res["corr_no_xmas"] > best["corr_no_xmas"]).sum()) + 1
    log(f"\n→ 1위: DAY 1 = {best['day1']} (상관 {best['corr']:.3f})")
    log(f"  같은 월·일({best['DAY1_월일']})로 시작하는 연도 후보: "
        + ", ".join(f"{r.day1.year}({r.corr:.3f})" for r in same_md.itertuples()))
    log(f"  다른 월·일 중 최고 후보({by_md.index[1]})와의 차이: {gap:.3f} / 크리스마스 제외 시 이 후보의 순위: {rank_nx}위")
    if gap < 0.15 or rank_nx > 5:
        log("  ⚠️ 판별력이 충분하지 않습니다. 날짜를 확정하지 말고 결과표를 검토하세요.")
    else:
        log("  판별력 양호: 월·일은 뚜렷하게 정해지고, 크리스마스 하나에만 의존하지 않습니다.")
        if len(same_md) > 1 and same_md.iloc[0]["corr"] - same_md.iloc[1]["corr"] < 0.02:
            log("  참고: 연도는 부활절 위치로만 구분되어 확신하기 어렵습니다. 부활절 관련 피처는 신중히 사용하세요.")

    day1 = best["day1"]
    chk = pd.DataFrame(holiday_days(day1, len(daily)), columns=["holiday", "offset", "DAY"])
    chk = chk.merge(daily[["DAY", "r_traffic", "r_fresh"]], on="DAY", how="left").merge(
        sig[["holiday", "offset", "m5_ratio"]], on=["holiday", "offset"], how="left")
    chk["date"] = chk["DAY"].map(lambda x: day1 + dt.timedelta(days=int(x) - 1))
    chk = chk[["holiday", "offset", "DAY", "date", "r_traffic", "r_fresh", "m5_ratio"]].round(3)
    chk.to_csv(REPORT_DIR / "anchor_holiday_check.csv", index=False, encoding="utf-8-sig")
    key = chk[chk["holiday"].isin(["Thanksgiving", "Christmas", "NewYear", "IndependenceDay", "Easter", "MemorialDay", "LaborDay"])]
    log("\n[1위 후보 기준 주요 공휴일 확인] (r_traffic: trans-prod 방문 가구 이상도, m5_ratio: M5 정답 패턴)")
    log(key.to_string(index=False))

    daily["date"] = daily["DAY"].map(lambda x: day1 + dt.timedelta(days=int(x) - 1))
    daily["weekday"] = daily["date"].map(lambda z: WEEKDAYS_KO[z.weekday()])
    hol = chk[chk["offset"] == 0].set_index("DAY")["holiday"]
    daily["holiday"] = daily["DAY"].map(hol)
    anom = pd.concat([daily.nsmallest(12, "r_traffic"), daily.nlargest(12, "r_traffic")])
    anom[["DAY", "date", "weekday", "r_traffic", "r_fresh", "holiday"]].round(3).to_csv(
        REPORT_DIR / "trans_anomalies.csv", index=False, encoding="utf-8-sig")
    log("\n[trans-prod 에서 평소와 가장 달랐던 날] (1위 후보 날짜 기준)")
    log(anom[["DAY", "date", "weekday", "r_traffic", "r_fresh", "holiday"]].round(3).to_string(index=False))

    cal = daily[["DAY", "date", "weekday"]].copy()
    rows = []
    for name, off, day in holiday_days(day1, len(daily)):
        rows.append({"DAY": day, "holiday": name, "offset": off})
    hw = pd.DataFrame(rows)
    cal = cal.merge(hw[hw["offset"] == 0][["DAY", "holiday"]], on="DAY", how="left")
    cal.to_csv(REPORT_DIR / "trans_calendar.csv", index=False, encoding="utf-8-sig")
    log("\n완료! reports/anchor_*.csv, trans_anomalies.csv, trans_calendar.csv 확인")
    log("※ 동점 후보는 월·일 배치가 같은 다른 연도입니다. 부활절처럼 해마다 날짜가 바뀌는 공휴일만 연도에 따라 달라집니다.")


if __name__ == "__main__":
    main()