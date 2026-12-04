#!/usr/bin/env python3
"""
safety_stock.py — 안전재고량 계산 (서비스 수준 95%)

[이 파일의 역할 한 줄]
  수요모델(finalmodel.py)의 forecast 결과(forecast, q95)로
  '리드타임 동안 95% 확률로 품절을 막는 안전재고'를 상품(시계열)별로 계산한다.

[계산 방식]
  보호 기간 P = 리드타임 L + 발주 주기 R (일).  h = 1~P 일 후 예측을 사용한다.
    d_h          = max(q95_h - forecast_h, 0)     # h일 후 수요의 95% 상한 편차 (모델이 오차 분포에서 직접 구함)
    안전재고(SS) = sqrt( Σ d_h²  +  2·ρ · Σ_{i<j} d_i·d_j )
    리드타임 수요 = Σ forecast_h
    재주문점      = 리드타임 수요 + SS
  - 신선식품은 0이 많고 한쪽으로 치우쳐 있어 'z(1.645) × sigma' 정규 근사는 95%에 못 미침
    (검증: 92.6~94.0%). 그래서 정규분포 가정이 없는 q95 편차를 쓴다.
  - 단순 합(Σ d_h)은 하루하루의 오차가 동시에 크게 빗나간다고 가정해 과하게 크다 (검증: 리드타임 2일 이상에서 97.5~98.8%).
  - 호라이즌 간 오차 상관은 평균 약 0.08이라 ρ = 0.08 로 둔다.
    검증(평가 구간 active 행): 리드타임 1·2·3·5·7일 모두 실제 커버리지 95.3·94.9·95.3·95.3·95.3%

[가정·주의]
  - 서비스 수준은 95% 전용입니다 (모델이 q95 를 내므로). 다른 수준은 ρ 를 다시 검증해야 해서 막아 둠.
  - 모델 예측은 1~7일 후까지라 보호 기간은 최대 7일.
  - forecast 는 '최근 할인 수준이 이어진다고 볼 때의 수요'입니다. 할인을 바꾸는 시나리오에 쓸 때는
    forecast_share/README.md 의 할인 보정 안내를 먼저 적용하세요.
  - 검증은 active=True(최근 56일 내 판매) 행 기준입니다. 필터링은 호출하는 쪽에서 하세요.

[입출력]
  입력 : forecast.csv 와 같은 열 이름을 가진 DataFrame (keys + h, forecast, q95)
  출력 : keys + lead_time_demand, safety_stock, safety_stock_units (입력은 수정하지 않음)

[사용 예]
  from safety_stock import calc_safety_stock
  ss = calc_safety_stock(fc_df, lead_time_days=3)
"""
from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

# ============================== 설정 ==============================
SERVICE_LEVEL = 0.95                       # 서비스 수준 (이 값만 지원)
HORIZON_MAX = 7                            # 모델이 예측하는 최대 일수 (h = 1~7)
HORIZON_CORR = 0.08                        # 호라이즌 간 오차 상관 (표준화 오차 평균 쌍 상관, 평가 구간에서 측정)
DEFAULT_KEYS = ("origin_day", "series_id")  # 한 번의 발주 결정을 구분하는 열

COL_H = "h"                                # 며칠 후 예측인지
COL_FORECAST = "forecast"                  # 예측 수요 (편향 보정 적용)
COL_UPPER = "q95"                          # 수요가 이 값 이하일 확률 95%
# ==================================================================


def calc_safety_stock(
    df: pd.DataFrame,
    lead_time_days: int,
    review_period_days: int = 0,
    service_level: float = SERVICE_LEVEL,
    keys: Sequence[str] = DEFAULT_KEYS,
    fill_missing_days: bool = False,
) -> pd.DataFrame:
    """발주 결정(keys)별 안전재고를 계산한다.

    Parameters
    ----------
    df : forecast 결과. keys 열과 h, forecast, q95 열이 있어야 한다.
    lead_time_days : 발주 후 입고까지 걸리는 일수 L (1 이상).
    review_period_days : 발주 주기 R (일). 매일 발주하는 정기 발주면 1, 수시 발주면 0 (기본).
        보호 기간 = L + R 이며 7일을 넘을 수 없다.
    service_level : 서비스 수준. 0.95 만 지원.
    keys : 발주 결정 하나를 가리키는 열. 같은 (keys, h) 행이 둘 이상이면 오류.
    fill_missing_days : False(기본)면 h=1~보호기간 중 행이 빠진 결정은 NaN 으로 둔다
        (품절 위험을 조용히 낮춰 계산하지 않기 위함).
        True 면 빠진 날은 휴무일 등으로 보고 수요 0, 불확실성 0 으로 계산한다.

    Returns
    -------
    keys + [lead_time_demand, safety_stock, safety_stock_units] 열의 DataFrame.
      lead_time_demand   : 보호 기간 동안의 예측 수요 합
      safety_stock       : 안전재고 (소수)
      safety_stock_units : 안전재고를 올림한 정수 수량 (NaN 이면 <NA>)
    """
    keys = list(keys)
    period = _check_args(df, keys, lead_time_days, review_period_days, service_level)

    d = df.loc[df[COL_H].between(1, period), keys + [COL_H, COL_FORECAST, COL_UPPER]].copy()
    _check_unique(d, keys)

    # 95% 상한 편차 (모델 q95 가 0으로 잘린 경우를 위해 음수는 0)
    d["_dev"] = (d[COL_UPPER] - d[COL_FORECAST]).clip(lower=0)
    d["_dev2"] = d["_dev"] ** 2

    g = d.groupby(keys, sort=False)
    out = g.agg(
        n_days=(COL_H, "count"),
        lead_time_demand=(COL_FORECAST, "sum"),
        _s1=("_dev", "sum"),
        _s2=("_dev2", "sum"),
    )
    # Σ_{i<j} d_i d_j = ((Σd)² - Σd²) / 2  →  분산 = Σd² + 2ρ·Σ_{i<j} d_i d_j
    var = out["_s2"] + HORIZON_CORR * (out["_s1"] ** 2 - out["_s2"])
    out["safety_stock"] = np.sqrt(var.clip(lower=0))

    if not fill_missing_days:
        out.loc[out["n_days"] < period, ["lead_time_demand", "safety_stock"]] = np.nan

    out["safety_stock_units"] = np.ceil(out["safety_stock"]).astype("Int64")
    return out[["lead_time_demand", "safety_stock", "safety_stock_units"]].reset_index()


def _check_args(df: pd.DataFrame, keys: list[str], lead_time_days: int,
                review_period_days: int, service_level: float) -> int:
    """입력 검증. 통과하면 보호 기간(L+R)을 돌려준다."""
    if not np.isclose(service_level, SERVICE_LEVEL):
        raise ValueError(f"service_level 은 {SERVICE_LEVEL} 만 지원합니다 (받은 값: {service_level}).")
    if int(lead_time_days) != lead_time_days or lead_time_days < 1:
        raise ValueError(f"lead_time_days 는 1 이상의 정수여야 합니다 (받은 값: {lead_time_days}).")
    if int(review_period_days) != review_period_days or review_period_days < 0:
        raise ValueError(f"review_period_days 는 0 이상의 정수여야 합니다 (받은 값: {review_period_days}).")
    period = int(lead_time_days + review_period_days)
    if period > HORIZON_MAX:
        raise ValueError(f"보호 기간(리드타임 + 발주 주기) {period}일은 모델 예측 범위({HORIZON_MAX}일)를 넘습니다.")
    missing = [c for c in [*keys, COL_H, COL_FORECAST, COL_UPPER] if c not in df.columns]
    if missing:
        raise ValueError(f"필요한 열이 없습니다: {missing}")
    return period


def _check_unique(d: pd.DataFrame, keys: list[str]) -> None:
    """같은 (keys, h) 가 중복이면 수요가 이중으로 더해지므로 막는다."""
    if d.duplicated(keys + [COL_H]).any():
        raise ValueError(f"({', '.join(keys)}, {COL_H}) 가 중복된 행이 있습니다. "
                         "같은 발주 결정에 예측이 하나만 오도록 keys 를 확인하세요.")
