"""
SDP(확률적 동적계획법) 기반 최적 동적 할인
=====================================================
문제 정의 (MDP)
  상태 s = (t, I)     t: 남은 유통기한(일, L..1), I: 현재 재고(개)
  행동 a = d          d ∈ {0, 5, 10, 15, 20, 30}%
  수요                X ~ Poisson( Q_h · g(t) · exp(β_discount·[-log(1-d)]) ), h = L-t+1
                      g(t) = 1 - ((L - t)/L)^β_freshness   (신선도 감소)
  판매                S = min(I, X)  (못 판 수요는 소실)
  보상                p0·(1-d)·S
  종료(t=0)           남은 재고 × 폐기비용 차감
  ※ 원가는 입고 시점에 이미 지출(매몰비용) → 할인 결정에는 영향 없음. 이익 계산 때만 차감.

풀이 (역방향 귀납, Bellman 방정식)
  V_0(I)   = -w·I
  V_t(I)   = max_d  E[ p0(1-d)·S + V_{t-1}(I - S) ]
  π(t, I)  = 위 max 를 달성하는 d

근거: Haijema et al.(2026, IJPE 292)도 신선식품 동적 할인 MDP 를 SDP(가치반복)로 풂.
단순화: 같은 날 입고된 한 묶음 재고만 다룸 (Haijema 원안은 연령별 재고 벡터).
할인 반응계수 β_discount는 discount_beta_pipeline.py가 상인의 과거 판매·할인 이력에서 추정한다.
고정 elasticity=1.5는 사용하지 않는다.
"""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from scipy.stats import poisson
from demand_curve import expand_forecast
from discount_beta_pipeline import elasticity_for_sdp, prepare_discount_history
from discount_beta_adapter import estimate_discount_betas

DISCOUNTS = (0.00, 0.05, 0.10, 0.15, 0.20, 0.30)


def prepare_discount_history(transactions, products):
    """Dunnhumby 거래·상품 테이블 → 상품×점포×일 관측치.

    소매 할인율 = -RETAIL_DISC / (SALES_VALUE - RETAIL_DISC).
    반품·무상 거래 및 가격이 유효하지 않은 행은 제외한다.
    """
    keys = ["DAY", "STORE_ID", "PRODUCT_ID"]
    data = transactions[keys + ["QUANTITY", "SALES_VALUE", "RETAIL_DISC"]].copy()
    data["discount_amount"] = -data["RETAIL_DISC"]
    data["regular_value"] = data["SALES_VALUE"] + data["discount_amount"]
    data = data.loc[
        (data["QUANTITY"] > 0) & (data["SALES_VALUE"] > 0)
        & (data["discount_amount"] >= 0)
    ]
    daily = data.groupby(keys, as_index=False)[
        ["QUANTITY", "discount_amount", "regular_value"]
    ].sum()
    daily["discount_rate"] = daily["discount_amount"] / daily["regular_value"]
    categories = products[["PRODUCT_ID", "COMMODITY_DESC", "SUB_COMMODITY_DESC"]]
    return daily.merge(categories, on="PRODUCT_ID", validate="many_to_one")


def fit_elasticities(history):
    """준비된 상품·기간별 판매와 할인 이력에 제공받은 β 추정기를 적용한다."""
    return estimate_discount_betas(history)


@dataclass
class SDPDecision:
    discount_rate: float
    discount_percent: int
    remaining_shelf_life: int
    inventory: int
    expected_value: float           # 최적 할인 시 기대 가치(남은 기간 매출 - 폐기비용)
    value_by_discount: dict         # 할인율별 기대 가치 → 대시보드 '추천 사유'
    gain_vs_no_discount: float      # 정가 유지 대비 기대 가치 증가분
    sales_by_discount: dict = None  # 할인율별 남은 기간 기대 판매량(오늘 그 할인율, 이후 최적 정책)
    waste_by_discount: dict = None  # 할인율별 유통기한 끝 기대 폐기량(같은 가정)


class SDPDynamicMarkdown:
    def __init__(self, q_base, shelf_life, beta_table, commodity, sub_commodity,
                 freshness_beta=2.0, price=1.0, disposal_cost=0.05,
                 discounts=DISCOUNTS, I_max=None):
        """
        q_base       : 할인 없는 수요. 단일 값 또는 h=1~7 예측값 배열
        shelf_life   : 유통기한 L (일)
        beta_table   : fit_elasticities(history)가 만든 β 결과표
        commodity    : 현재 상품의 Commodity
        sub_commodity: 현재 상품의 Sub Commodity
        freshness_beta: 신선도 감소 지수 β_freshness               ← 가정 (기본 2.0)
        price        : 정가 p0 (정규화 1.0 또는 실제 단가)
        disposal_cost: 폐기 1개당 비용 (정가 대비 비율 × price)      ← 가정
        I_max        : 계산할 최대 재고. None 이면 Q_base·L·3
        """
        self.L = int(shelf_life)
        self.q_by_day = expand_forecast(q_base, self.L)
        self.q_base = float(self.q_by_day[0])
        self.commodity = str(commodity).strip().upper()
        self.commodity = "CHEESE" if self.commodity == "CHEESES" else self.commodity
        self.sub_commodity = str(sub_commodity).strip().upper()
        self.discount_beta = elasticity_for_sdp(
            beta_table, self.commodity, self.sub_commodity
        )
        source_row = beta_table.loc[
            beta_table["commodity"].eq(self.commodity)
            & beta_table["sub_commodity"].eq(self.sub_commodity)
        ]
        self.beta_source = source_row.iloc[0]["beta_source"]
        self.freshness_beta = float(freshness_beta)
        self.price = float(price)
        self.w = float(disposal_cost) * self.price
        self.discounts = np.array(discounts)
        if self.L < 1 or not np.isfinite(self.price) or self.price <= 0:
            raise ValueError("유통기한은 1일 이상, 정가는 양수여야 합니다.")
        if np.any((self.discounts < 0) | (self.discounts > 0.90)):
            raise ValueError("할인율은 0~0.90이어야 합니다.")
        self.I_max = int(I_max if I_max is not None else np.ceil(self.q_by_day.sum() * 3))
        self.policy = None   # policy[t, I]  (t = 1..L, 할인율)
        self.Q = None        # Q[t, k, I]   (k 번째 할인율 선택 시 기대 가치)
        self.V = None        # V[t, I]

    # ── 수요 모델 ──
    def freshness(self, t):
        return 1 - ((self.L - t) / self.L) ** self.freshness_beta

    def demand_mean(self, t, d):
        # β 파이프라인의 음이항 회귀식과 동일하게 할인율을 -log(1-d)로 변환한다.
        price_change = -np.log1p(-d)
        lift = np.exp(self.discount_beta * price_change)
        return self.q_by_day[self.L - t] * self.freshness(t) * lift

    # ── SDP 풀이 ──
    def solve(self):
        L, n_I, n_d = self.L, self.I_max + 1, len(self.discounts)
        I_grid = np.arange(n_I)
        V = np.zeros((L + 1, n_I))
        Q = np.zeros((L + 1, n_d, n_I))
        policy = np.zeros((L + 1, n_I))
        V[0] = -self.w * I_grid
        # 같은 점화식으로 기대 판매량·기대 폐기량도 함께 계산한다(V·정책에는 영향 없음).
        S_best, W_best = np.zeros(n_I), I_grid.astype(float)
        S = np.zeros((L + 1, n_d, n_I))
        W = np.zeros((L + 1, n_d, n_I))

        for t in range(1, L + 1):
            for k, d in enumerate(self.discounts):
                pmf = poisson.pmf(I_grid, self.demand_mean(t, d))
                cdf_before = np.concatenate(([0.0], np.cumsum(pmf)[:-1]))  # P(X < I)
                unit_rev = self.price * (1 - d)
                tail = 1 - cdf_before
                truncated_sales = np.concatenate(([0.0], np.cumsum(I_grid * pmf)[:-1]))
                continuation = np.convolve(pmf, V[t - 1])[:n_I]
                Q[t, k] = (unit_rev * (truncated_sales + I_grid * tail)
                           + continuation + (tail - pmf) * V[t - 1][0])
                S[t, k] = (truncated_sales + I_grid * tail
                           + np.convolve(pmf, S_best)[:n_I] + (tail - pmf) * S_best[0])
                W[t, k] = np.convolve(pmf, W_best)[:n_I] + (tail - pmf) * W_best[0]
            best = np.argmax(Q[t] + 1e-9 * np.arange(n_d)[::-1, None], axis=0)  # 동률이면 낮은 할인
            policy[t] = self.discounts[best]
            V[t] = Q[t, best, I_grid]
            S_best, W_best = S[t, best, I_grid], W[t, best, I_grid]

        self.V, self.Q, self.policy = V, Q, policy
        self.S, self.W = S, W
        return self

    # ── 조회 ──
    def decide(self, remaining_shelf_life, inventory):
        if self.policy is None:
            self.solve()
        t = int(remaining_shelf_life)
        I = int(min(max(inventory, 0), self.I_max))
        if not 1 <= t <= self.L:
            raise ValueError(f"remaining_shelf_life must be 1..{self.L}")
        vals = {f"{int(d * 100)}%": round(float(self.Q[t, k, I]), 3)
                for k, d in enumerate(self.discounts)}
        d = float(self.policy[t, I])
        sales = {f"{int(x * 100)}%": round(float(self.S[t, k, I]), 3) for k, x in enumerate(self.discounts)}
        waste = {f"{int(x * 100)}%": round(float(self.W[t, k, I]), 3) for k, x in enumerate(self.discounts)}
        return SDPDecision(d, int(round(d * 100)), t, I, round(float(self.V[t, I]), 3),
                           vals, round(float(self.V[t, I] - self.Q[t, 0, I]), 3), sales, waste)

    def policy_fn(self):
        """시뮬레이터용 함수 policy_fn(t, I) → 할인율"""
        if self.policy is None:
            self.solve()
        pol, I_max = self.policy, self.I_max
        return lambda t, I: float(pol[t, min(int(I), I_max)])

    def policy_table(self, step=None):
        """행: 남은 유통기한, 열: 재고 → 할인율(%) 표. 대시보드/CSV 저장용"""
        if self.policy is None:
            self.solve()
        step = step or max(1, self.I_max // 10)
        cols = list(range(0, self.I_max + 1, step))
        return pd.DataFrame((self.policy[1:, cols] * 100).round().astype(int),
                            index=[f"t={t}" for t in range(1, self.L + 1)],
                            columns=[f"I={c}" for c in cols])


def make_policy(q_base, L, beta_table, commodity, sub_commodity,
                freshness_beta=2.0, price=1.0, disposal_cost=0.05, I_max=None):
    """최종 할인 β를 조회하여 SDP 정책 함수를 만든다."""
    return SDPDynamicMarkdown(
        q_base=q_base,
        shelf_life=L,
        beta_table=beta_table,
        commodity=commodity,
        sub_commodity=sub_commodity,
        freshness_beta=freshness_beta,
        price=price,
        disposal_cost=disposal_cost,
        I_max=I_max,
    ).solve().policy_fn()


# ─────────────────────────────────────────────
# 테스트 (assert 로 성질 검증)
# ─────────────────────────────────────────────
def _tests():
    beta_table = pd.DataFrame({
        "commodity": ["TEST"],
        "sub_commodity": ["TEST_SUB"],
        "final_beta": [1.5],
        "beta_source": ["sub_direct"],
    })
    zero_beta_table = beta_table.assign(final_beta=0.0)
    m = SDPDynamicMarkdown(
        q_base=12, shelf_life=5, beta_table=beta_table,
        commodity="TEST", sub_commodity="TEST_SUB", I_max=60
    ).solve()
    P = m.policy
    # 1) 재고 0 이면 할인 없음
    assert all(P[t, 0] == 0 for t in range(1, 6))
    # 2) 같은 유통기한이면 재고가 많을수록 할인 같거나 큼 (단조성)
    for t in range(1, 6):
        assert np.all(np.diff(P[t]) >= -1e-12), f"t={t} 재고 단조성 위반"
    # 3) 같은 재고면 유통기한이 짧을수록 할인 같거나 큼
    for I in range(61):
        assert np.all(np.diff(P[1:, I]) <= 1e-12), f"I={I} 유통기한 단조성 위반"
    # 4) β=0이면 할인 반응이 없으므로 할인할 이유 없음
    m0 = SDPDynamicMarkdown(
        q_base=12, shelf_life=5, beta_table=zero_beta_table,
        commodity="TEST", sub_commodity="TEST_SUB", I_max=60
    ).solve()
    assert m0.policy[1:].max() == 0
    # 5) 최적 가치 ≥ 정가 유지 가치 (최적화가 손해일 수 없음)
    assert np.all(m.V[1:] >= m.Q[1:, 0, :] - 1e-9)
    # 6) 재고가 아주 적으면(품절 위험 큼) 할인 0
    assert m.decide(2, 3).discount_percent == 0
    print("SDP 테스트 6개 통과")


if __name__ == "__main__":
    import time
    _tests()
    t0 = time.time()
    demo_beta_table = pd.DataFrame({
        "commodity": ["TEST"],
        "sub_commodity": ["TEST_SUB"],
        "final_beta": [1.5],
        "beta_source": ["sub_direct"],
    })
    m = SDPDynamicMarkdown(
        q_base=12, shelf_life=5, beta_table=demo_beta_table,
        commodity="TEST", sub_commodity="TEST_SUB", I_max=61
    ).solve()
    print(f"계산 시간: {time.time() - t0:.2f}초\n")
    print("정책표 (할인율 %)")
    print(m.policy_table(step=7).to_string())
    print("\n예시: 남은 유통기한 2일, 재고 30개")
    dec = m.decide(2, 30)
    print(f"  추천 할인: {dec.discount_percent}%")
    print(f"  할인율별 기대 가치: {dec.value_by_discount}")
    print(f"  정가 유지 대비 +{dec.gain_vs_no_discount}")
