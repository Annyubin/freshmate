# -*- coding: utf-8 -*-
"""일 단위 재고 원장 (⑥ 동적 할인 결정의 '현재 재고' 입력 + ⑦ 평가 지표 집계).
규칙: 재발주일(t>0, t % W == 0)에 Order-up-to S 로 당일 입고(리드타임<1일) → FIFO 판매 → 노화 → 유통기한 도달분 폐기."""
from __future__ import annotations


class InventoryLedger:
    def __init__(self, S: dict, W: dict, SL: dict):
        self.S = {k: float(v) for k, v in S.items()}
        self.W = {k: int(v) for k, v in W.items()}
        self.SL = {k: int(v) for k, v in SL.items()}
        self.b = {k: ([[self.S[k], 0]] if self.S[k] > 0 else []) for k in self.S}   # [수량, 경과일]
        self.t = {k: 0 for k in self.S}
        z = lambda: {k: 0.0 for k in self.S}
        self.demand, self.sold, self.lost, self.waste = z(), z(), z(), z()
        self.received = dict(self.S)                                                   # 초기재고 입고분
        self.stockout_days = {k: 0 for k in self.S}

    # ---- ⑥ 입력용 조회 ----
    def on_hand(self, k) -> float:
        return sum(x[0] for x in self.b[k])

    def remaining_life(self, k) -> list:
        """[(수량, 잔여 유통기한일)] — 동적 할인(임박 상품 할인) 규칙/SDP 상태변수로 사용"""
        return [(x[0], self.SL[k] - x[1]) for x in self.b[k]]

    def is_reorder_day(self, k) -> bool:
        return self.t[k] > 0 and self.t[k] % self.W[k] == 0

    # ---- 하루 진행 ----
    def step(self, k, demand: float):
        if self.is_reorder_day(k):
            q = max(self.S[k] - self.on_hand(k), 0.0)
            if q > 0:
                self.b[k].append([q, 0])
                self.received[k] += q
        rem = float(demand)
        for x in self.b[k]:
            if rem <= 0:
                break
            take = min(x[0], rem)
            x[0] -= take
            rem -= take
        self.demand[k] += demand
        self.sold[k] += demand - rem
        self.lost[k] += rem
        self.stockout_days[k] += int(rem > 1e-9)
        for x in self.b[k]:
            x[1] += 1
        self.waste[k] += sum(x[0] for x in self.b[k] if x[1] >= self.SL[k])
        self.b[k] = [x for x in self.b[k] if x[1] < self.SL[k] and x[0] > 1e-9]
        self.t[k] += 1

    def summary(self):
        import pandas as pd
        df = pd.DataFrame({"demand": self.demand, "sold": self.sold, "lost": self.lost, "waste": self.waste,
                           "received": self.received, "stockout_days": self.stockout_days})
        df.index.name = "key"
        df["fill_rate"] = df.sold / df.demand.where(df.demand > 0)
        df["waste_rate"] = df.waste / df.received.where(df.received > 0)
        return df.reset_index()
