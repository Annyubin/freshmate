# -*- coding: utf-8 -*-
"""프로젝트 파이프라인 (준비 단계 ①~④ + ★초기재고 + 일일 운영 단계 ⑤~⑦) 통합 실행기

  준비 단계                                     ★ 신규                    일일 운영 단계(매일 반복)
  ① 데이터 정리 ─▶ ② 수요예측 모델 ─┐
  ③ 유통기한 매핑 ──────────────────┼─▶ build_initial_inventory ─▶ ⑤ 일별 수요예측 ─▶ ⑥ 동적 할인 ─▶ ⑦ 시뮬레이션 평가
  ④ 가격탄력성 추정 ────────────────┘         (현재 재고 = Ledger)      ▲                 │(재고 참조)        │
                                                                         └──── 재고·판매 반영 ◀────────────────────┘

 기존 단계 코드는 훅(콜백)으로 연결한다. 훅을 안 주면 해당 단계는 건너뛰고(할인 없음, 예측 미사용) 초기재고 정책만 평가한다.
   forecast_fn(day, keys)                      -> {key: 예측수요}                       (⑤)
   discount_fn(day, forecast, ledger, elast)   -> {key: 할인율}                          (⑥ 규칙기반/SDP)
   demand_effect_fn(rate, elast, key)          -> 수요 배수 (예: (1-rate)**elast)         (④ 탄력성 반영)
   order_up_to_fn(day, key, ledger)            -> 재발주일의 목표재고 S (동적 S, 기본은 정적 S)
"""
from __future__ import annotations

import argparse
from typing import Callable, Optional

import numpy as np
import pandas as pd

import initial_stock as m
from stage_initial_stock import build_initial_inventory


def make_forecast_fn_from_table(fc: pd.DataFrame, key_col="series_id", day_col="target_day",
                                val_col="forecast", h_col="h"):
    """예측결과 표(예: zip의 forecast.csv)를 ⑤ 단계 훅으로 사용 (h 최소행)"""
    f = fc[fc[h_col] == fc[h_col].min()]
    by_day = {d: dict(zip(g[key_col].astype(str), g[val_col])) for d, g in f.groupby(day_col)}
    return lambda day, keys=None: by_day.get(day, {})


def run(sales: pd.DataFrame, meta: Optional[pd.DataFrame] = None, cfg: Optional[m.Config] = None,
        asof_day: Optional[int] = None, end_day: Optional[int] = None, elasticity=None,
        forecast_fn: Optional[Callable] = None, discount_fn: Optional[Callable] = None,
        demand_effect_fn: Optional[Callable] = None, order_up_to_fn: Optional[Callable] = None,
        margin_rate: Optional[float] = None, cost_rate: Optional[float] = None, val_days: Optional[int] = None):
    cfg = cfg or m.Config()
    # ①③★  데이터 정리 → 유통기한/기준일수 → 초기재고·재발주 정책 → 현재 재고(Ledger)
    policy, ledger, ctx = build_initial_inventory(sales, meta, cfg, asof_day, margin_rate, cost_rate, val_days)
    open_days, series, asof = ctx["open_days"], ctx["series"], ctx["asof"]
    days = [(i, int(d)) for i, d in enumerate(open_days) if d >= asof and (end_day is None or d <= end_day)]
    keys = list(series)
    # ⑤⑥⑦ 일일 운영 루프
    for i, day in days:
        fc = forecast_fn(day, keys) if forecast_fn else {}                         # ⑤ 다음 날 수요예측
        disc = discount_fn(day, fc, ledger, elasticity) if discount_fn else {}      # ⑥ 동적 할인 결정(현재 재고 참조)
        for k in keys:
            if order_up_to_fn and ledger.is_reorder_day(k):
                ledger.S[k] = float(order_up_to_fn(day, k, ledger))
            dem = series[k][i]
            rate = disc.get(k, 0.0)
            if rate and demand_effect_fn:
                dem = dem * demand_effect_fn(rate, elasticity, k)
            ledger.step(k, dem)                                                     # 판매·재고 반영
    result = ledger.summary()                                                      # ⑦ 평가 지표
    tot = result[["demand", "sold", "lost", "waste", "received"]].sum()
    metrics = dict(fill_rate=tot.sold / tot.demand, waste_rate=tot.waste / tot.received,
                   lost_qty=tot.lost, waste_qty=tot.waste, days=len(days))
    return dict(policy=policy, result=result, metrics=metrics, ctx=ctx, ledger=ledger)


def main(argv=None):
    p = argparse.ArgumentParser(description="초기재고 단계가 포함된 통합 파이프라인")
    p.add_argument("sales"); p.add_argument("--meta"); p.add_argument("--asof", type=int)
    p.add_argument("--end", type=int); p.add_argument("--safety-k", type=float, default=0.0)
    p.add_argument("--margin-rate", type=float, help="마진율(예: 30). 원가율과 함께 주면 k 자동 선택")
    p.add_argument("--cost-rate", type=float, help="원가율(예: 70)")
    p.add_argument("--val-days", type=int, help="k 선택용 이력 검증 영업일 수")
    p.add_argument("--forecast", help="예측결과 표(⑤ 훅용, 선택)")
    p.add_argument("-o", "--output", default="pipeline_result.xlsx")
    a = p.parse_args(argv)
    sales = m.load_table(a.sales); meta = m.load_table(a.meta) if a.meta else None
    ffn = make_forecast_fn_from_table(m.load_table(a.forecast)) if a.forecast else None
    out = run(sales, meta, m.Config(safety_k=a.safety_k), a.asof, a.end, forecast_fn=ffn,
              margin_rate=a.margin_rate, cost_rate=a.cost_rate, val_days=a.val_days)
    with pd.ExcelWriter(a.output) as xw:
        out["policy"].to_excel(xw, sheet_name="initial_stock_policy", index=False)
        out["result"].to_excel(xw, sheet_name="evaluation", index=False)
        if out["ctx"]["k_selection"]:
            out["ctx"]["k_selection"]["table"].to_excel(xw, sheet_name="k_selection", index=False)
    ks = out["ctx"]["k_selection"]
    if ks: print(f"r={ks['r']:.4f}  전체 k={ks['global_k']}  W별 k={ks['by_window']}")
    print(out["metrics"])


if __name__ == "__main__":
    main()
