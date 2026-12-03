# -*- coding: utf-8 -*-
"""안전재고 가중치 k (S = 평균 W일 판매 + k·σ) 탐색.
   - 검증기간을 앞/뒤로 나눠 앞(선택 구간)에서 k를 고르고 뒤(홀드아웃)에서 성능을 재확인한다.
   - 선택 기준 ① 충족률 목표 하에서 폐기 최소  ② 품절:폐기 비용비 r 에서 총비용 최소 (cost = r·품절량 + 폐기량)"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

import initial_stock as m


def _sim_all(train, test, prod, k, rounding="ceil"):
    cfg = m.Config(safety_k=float(k), rounding=rounding)
    st = m.compute_initial_stock(train, prod, cfg).merge(prod[["_key", "window_days", "shelf_life_days"]])
    rows = []
    for key, S, W, SL in zip(st._key, st.initial_stock, st.window_days, st.shelf_life_days):
        o = m.simulate(test[key], float(S), int(W), int(max(1, math.floor(SL))))
        o["_key"] = key; o["W"] = int(W)
        rows.append(o)
    return pd.DataFrame(rows)


def _agg(b):
    s = b[["bt_demand", "bt_sold", "bt_lost", "bt_waste", "bt_received"]].sum()
    return pd.Series(dict(fill=s.bt_sold / s.bt_demand, waste=s.bt_waste / s.bt_received,
                          lost=s.bt_lost, waste_qty=s.bt_waste))


def search_k(series, prod, train_len, k_grid=None, select_frac=0.5, rounding="ceil"):
    k_grid = np.round(np.arange(0, 2.01, 0.1), 2) if k_grid is None else k_grid
    train = {k: v[:train_len] for k, v in series.items()}
    test_all = {k: v[train_len:] for k, v in series.items()}
    n = len(next(iter(test_all.values())))
    cut = int(n * select_frac)
    sel = {k: v[:cut] for k, v in test_all.items()}
    hold = {k: v[cut:] for k, v in test_all.items()}
    rows = []
    for k in k_grid:
        bs = _sim_all(train, sel, prod, k, rounding)
        bh = _sim_all(train, hold, prod, k, rounding)
        a, h = _agg(bs), _agg(bh)
        rows.append(dict(k=k, sel_fill=a.fill, sel_waste=a.waste, sel_lost=a.lost, sel_waste_qty=a.waste_qty,
                         hold_fill=h.fill, hold_waste=h.waste, hold_lost=h.lost, hold_waste_qty=h.waste_qty))
        # W 그룹별
        for W, g in bs.groupby("W"):
            x = _agg(g); rows[-1][f"sel_fill_W{W}"] = x.fill; rows[-1][f"sel_waste_W{W}"] = x.waste
            rows[-1][f"sel_lost_W{W}"] = x.lost; rows[-1][f"sel_wq_W{W}"] = x.waste_qty
    return pd.DataFrame(rows)


def recommend(curve: pd.DataFrame, fill_targets=(0.80, 0.85, 0.90), cost_ratios=(1, 2, 3, 5)):
    out = []
    for t in fill_targets:
        ok = curve[curve.sel_fill >= t]
        if len(ok):
            r = ok.sort_values("k").iloc[0]
            out.append(dict(criterion=f"충족률≥{t:.0%} 최소 k", k=r.k, sel_fill=r.sel_fill, sel_waste=r.sel_waste,
                            hold_fill=r.hold_fill, hold_waste=r.hold_waste))
        else:
            out.append(dict(criterion=f"충족률≥{t:.0%} 최소 k", k=np.nan))
    for r_ in cost_ratios:
        c = r_ * curve.sel_lost + curve.sel_waste_qty
        r = curve.loc[c.idxmin()]
        out.append(dict(criterion=f"비용비 품절:폐기={r_}:1 최소비용", k=r.k, sel_fill=r.sel_fill, sel_waste=r.sel_waste,
                        hold_fill=r.hold_fill, hold_waste=r.hold_waste))
    return pd.DataFrame(out)


def recommend_by_window(curve: pd.DataFrame, cost_ratio=2, windows=(3, 4, 5, 7)):
    rows = []
    for W in windows:
        if f"sel_lost_W{W}" not in curve: continue
        c = cost_ratio * curve[f"sel_lost_W{W}"] + curve[f"sel_wq_W{W}"]
        r = curve.loc[c.idxmin()]
        rows.append(dict(W=W, k=r.k, sel_fill=r[f"sel_fill_W{W}"], sel_waste=r[f"sel_waste_W{W}"]))
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# 마진율·원가율 입력 → 비용비 r → 이력 기반 k 자동 선택 (검증기간 누수 없음)
# --------------------------------------------------------------------------- #
def _pct(x: float) -> float:
    x = float(x)
    return x / 100.0 if x > 1 else x          # 30 → 0.30, 0.3 → 0.30 모두 허용


def cost_ratio(margin_rate: float, cost_rate: float) -> float:
    """r = 품절 1개 손실 ÷ 폐기 1개 손실.  판매가=1 로 두면 품절 손실=마진, 폐기 손실=원가
       예) 마진율 30%, 원가율 70%  →  r = 0.30 / 0.70 ≈ 0.4286"""
    mr, cr = _pct(margin_rate), _pct(cost_rate)
    if mr <= 0 or cr <= 0:
        raise ValueError("마진율과 원가율은 0보다 커야 합니다.")
    return mr / cr


def select_k(series_hist: dict, prod: pd.DataFrame, val_days: int, r: float, k_grid=None,
             rounding: str = "ceil", min_group_demand: float = 500.0, k_max: float = 0.0):
    """series_hist: asof 이전 이력만. 뒤쪽 val_days 영업일로 k를 고르고(앞쪽으로 재고 계산),
       비용 = r·품절량 + 폐기량 이 최소인 k 를 전체/기준일수별로 선택. 검증 수요가 min_group_demand 미만인 W 는 전체 k 사용."""
    k_grid = np.round(np.arange(-1.0, k_max + 0.001, 0.1), 2) if k_grid is None else k_grid   # k_max=0: 평균 초과 재고 금지
    n = len(next(iter(series_hist.values())))
    val_days = int(min(val_days, n // 2))
    train = {k: v[: n - val_days] for k, v in series_hist.items()}
    val = {k: v[n - val_days:] for k, v in series_hist.items()}
    rows = []
    for k in k_grid:
        b = _sim_all(train, val, prod, k, rounding)
        rec = dict(k=k, lost=b.bt_lost.sum(), waste_qty=b.bt_waste.sum(),
                   fill=b.bt_sold.sum() / b.bt_demand.sum(), waste=b.bt_waste.sum() / b.bt_received.sum())
        rec["cost"] = r * rec["lost"] + rec["waste_qty"]
        for W, g in b.groupby("W"):
            rec[f"lost_W{W}"] = g.bt_lost.sum(); rec[f"wq_W{W}"] = g.bt_waste.sum()
            rec[f"demand_W{W}"] = g.bt_demand.sum()
            rec[f"cost_W{W}"] = r * g.bt_lost.sum() + g.bt_waste.sum()
        rows.append(rec)
    tab = pd.DataFrame(rows)
    k_global = float(tab.loc[tab.cost.idxmin(), "k"])
    by_w = {}
    for c in [c for c in tab.columns if c.startswith("cost_W")]:
        W = int(c.split("W")[1])
        by_w[W] = float(tab.loc[tab[c].idxmin(), "k"]) if tab[f"demand_W{W}"].iloc[0] >= min_group_demand else k_global
    return dict(global_k=k_global, by_window=by_w, table=tab, r=r, val_days=val_days)
