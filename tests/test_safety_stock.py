"""safety_stock.py 단위 테스트 (pytest). 합성 데이터만 사용하므로 모델 파일이 없어도 실행된다."""
import numpy as np
import pandas as pd
import pytest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import safety_stock as ss  # noqa: E402  (teammate module, model/safety_stock.py)


def make_df(n_days=7, forecast=2.0, dev=1.0, series=("A",), origin=100):
    rows = [dict(origin_day=origin, series_id=s, h=h, forecast=forecast, q95=forecast + dev)
            for s in series for h in range(1, n_days + 1)]
    return pd.DataFrame(rows)


def expected(devs, rho=ss.HORIZON_CORR):
    devs = np.asarray(devs, float)
    cross = sum(devs[i] * devs[j] for i in range(len(devs)) for j in range(i + 1, len(devs)))
    return float(np.sqrt((devs ** 2).sum() + 2 * rho * cross))


def test_hand_calculation():
    out = ss.calc_safety_stock(make_df(), lead_time_days=3)
    assert out.loc[0, "lead_time_demand"] == pytest.approx(6.0)
    assert out.loc[0, "safety_stock"] == pytest.approx(expected([1, 1, 1]))
    assert out.loc[0, "safety_stock_units"] == 2          # 올림


def test_one_day_equals_q95_gap():
    out = ss.calc_safety_stock(make_df(), lead_time_days=1)
    assert out.loc[0, "safety_stock"] == pytest.approx(1.0)


def test_review_period_extends_horizon():
    a = ss.calc_safety_stock(make_df(), lead_time_days=2, review_period_days=1)
    b = ss.calc_safety_stock(make_df(), lead_time_days=3)
    assert a.loc[0, "safety_stock"] == pytest.approx(b.loc[0, "safety_stock"])


def test_monotone_in_lead_time():
    vals = [ss.calc_safety_stock(make_df(), lead_time_days=L).loc[0, "safety_stock"] for L in range(1, 8)]
    assert all(x < y for x, y in zip(vals, vals[1:]))


def test_negative_gap_is_clipped():
    df = make_df(dev=-0.5)                                # q95 < forecast (모델이 0으로 자른 경우)
    out = ss.calc_safety_stock(df, lead_time_days=3)
    assert out.loc[0, "safety_stock"] == 0


def test_missing_day_nan_by_default_and_zero_fill_option():
    df = make_df()
    df = df[df["h"] != 2]
    strict = ss.calc_safety_stock(df, lead_time_days=3)
    assert np.isnan(strict.loc[0, "safety_stock"]) and pd.isna(strict.loc[0, "safety_stock_units"])
    filled = ss.calc_safety_stock(df, lead_time_days=3, fill_missing_days=True)
    assert filled.loc[0, "safety_stock"] == pytest.approx(expected([1, 1]))
    assert filled.loc[0, "lead_time_demand"] == pytest.approx(4.0)


def test_rows_beyond_protection_period_are_ignored():
    a = ss.calc_safety_stock(make_df(n_days=7), lead_time_days=2)
    b = ss.calc_safety_stock(make_df(n_days=2), lead_time_days=2)
    assert a.loc[0, "safety_stock"] == pytest.approx(b.loc[0, "safety_stock"])


def test_multiple_decisions_and_input_untouched():
    df = pd.concat([make_df(series=("A", "B"), origin=100), make_df(series=("A",), dev=3.0, origin=101)])
    before = df.copy(deep=True)
    out = ss.calc_safety_stock(df, lead_time_days=2)
    pd.testing.assert_frame_equal(df, before)             # 입력 불변
    assert len(out) == 3
    assert list(out.columns[:2]) == ["origin_day", "series_id"]


def test_custom_keys_and_extra_columns_ok():
    df = make_df().assign(store="S1", sigma=1.0, actual=0.0)
    out = ss.calc_safety_stock(df, lead_time_days=2, keys=["series_id", "store"])
    assert list(out.columns[:2]) == ["series_id", "store"]


@pytest.mark.parametrize("kwargs", [
    dict(lead_time_days=0), dict(lead_time_days=8), dict(lead_time_days=2.5),
    dict(lead_time_days=5, review_period_days=3), dict(lead_time_days=2, review_period_days=-1),
    dict(lead_time_days=2, service_level=0.9),
])
def test_bad_arguments_raise(kwargs):
    with pytest.raises(ValueError):
        ss.calc_safety_stock(make_df(), **kwargs)


def test_missing_columns_and_duplicates_raise():
    with pytest.raises(ValueError):
        ss.calc_safety_stock(make_df().drop(columns="q95"), lead_time_days=2)
    with pytest.raises(ValueError):
        ss.calc_safety_stock(pd.concat([make_df(), make_df()]), lead_time_days=2)
