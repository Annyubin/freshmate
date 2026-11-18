"""95% 서비스 수준의 초기재고 계획. 실제 보유 재고와 구분한다."""

import math
from demand_curve import expand_forecast

Z = 1.65
FRESHNESS_BETA = 2.0


def freshness(remaining_days, shelf_life, beta=FRESHNESS_BETA):
    """남은 유통기한에 따른 수요 신선도 계수를 계산한다."""
    elapsed = shelf_life - remaining_days
    return 1 - (elapsed / shelf_life) ** beta


def initial_stock(q_base, sigma_e, shelf_life):
    """유통기한 동안의 예상 수요에 95% 안전재고를 더한다."""
    curve = expand_forecast(q_base, shelf_life)
    expected = sum(curve[shelf_life - day] * freshness(day, shelf_life)
                   for day in range(1, shelf_life + 1))
    return math.ceil(expected + Z * sigma_e * math.sqrt(shelf_life))
