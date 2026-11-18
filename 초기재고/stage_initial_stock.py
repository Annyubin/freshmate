# -*- coding: utf-8 -*-
"""[신규 단계] 초기재고량·재발주 주기 설정  — 파이프라인 ③ 유통기한 매핑 직후, 일일 운영 단계 직전에 삽입

   ① 데이터 정리(일별 판매량) ─┐
   ③ 유통기한 매핑 ───────────┼─▶ ★ build_initial_inventory() ─▶ InventoryLedger(현재 재고) ─▶ ⑤⑥⑦ 일일 루프
                              │       (W = min(유통기한, 7), S = W일 블록합 평균 + k·σ, 재발주 주기 = W)

   입력은 거래/판매 표 하나면 되고(열 이름 자동 인식), asof_day 이전 이력만 사용해 검증기간과 분리한다."""
from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd

import initial_stock as m
from inventory_ledger import InventoryLedger


def build_initial_inventory(sales: pd.DataFrame, meta: Optional[pd.DataFrame] = None,
                            cfg: Optional[m.Config] = None, asof_day: Optional[int] = None,
                            margin_rate: Optional[float] = None, cost_rate: Optional[float] = None,
                            val_days: Optional[int] = None, k_grid=None):
    """반환: policy(DataFrame, 제품별 W·S·재발주일), ledger(InventoryLedger), ctx(후속 단계용 중간산출물)
    margin_rate, cost_rate(예: 30, 70)를 주면 r = 마진/원가 로 이력 검증기간(val_days)에서 k(전체·W별)를 자동 선택한다."""
    import safety_k_search as K
    cfg = cfg or m.Config()
    sch = m.detect_schema(sales, cfg)
    d, rep, date_origin = m.clean_and_validate(sales, sch, cfg)
    open_days, closed = m.build_calendar(d, cfg)
    asof = int(asof_day) if asof_day is not None else int(d["_day"].max()) + 1
    d_hist = d[d["_day"] < asof]
    prod = m.assign_shelf_life(d, sch, cfg, meta)                     # ③ 유통기한 → 기준일수 W
    series = m.daily_matrix(d, open_days)                             # 전체 영업일 행렬 (검증기간 포함)
    ci = int(np.searchsorted(open_days, asof))                        # asof 이전 영업일 수
    train = {k: v[:ci] for k, v in series.items()}
    k_sel = None
    if margin_rate is not None and cost_rate is not None:             # 마진율·원가율 → r → k 자동 선택
        r = K.cost_ratio(margin_rate, cost_rate)
        k_sel = K.select_k(train, prod, val_days or min(139, ci // 3), r, k_grid, cfg.rounding)
        cfg.safety_k = k_sel["global_k"]; cfg.safety_k_by_window = k_sel["by_window"]
    stock = m.compute_initial_stock(train, prod, cfg)                 # W일 블록 평균(+k·σ)
    policy = prod.merge(stock, on="_key").rename(columns={"_key": "key", "_prod": "product_id"})
    policy["reorder_cycle_days"] = policy["window_days"]
    policy["plan_start_day"] = asof
    policy["next_reorder_day"] = asof + policy["window_days"]
    ledger = InventoryLedger(S=dict(zip(policy.key, policy.initial_stock)),
                             W=dict(zip(policy.key, policy.window_days)),
                             SL=dict(zip(policy.key, np.maximum(1, np.floor(policy.shelf_life_days)).astype(int))))
    ctx = dict(k_selection=k_sel, schema=sch, report=rep, open_days=open_days, closed_days=closed, series=series,
               train_len=ci, prod=prod, asof=asof, date_origin=date_origin)
    return policy, ledger, ctx
