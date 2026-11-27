"""신선식품 할인 반응계수(beta) 산출 파이프라인.

입력
----
1) 거래 데이터: Dunnhumby trans-prod 형식의 거래 행
2) category_shelf_life_v5.xlsx: 프로젝트의 최종 분류·유통기한 기준표

이 파일은 기존 pipeline_beta_results.xlsx 값을 읽지 않는다. 원본 거래 데이터와
최종 분류표만으로 동일한 규칙의 beta 결과를 다시 만든다.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf


# 파이프라인 의사결정 기준
DIRECT_MIN_N = 180
DIRECT_MIN_DISCOUNTED = 30
BETA_MIN, BETA_MAX = 0.0, 3.0


def _text(series: pd.Series) -> pd.Series:
    """분류값 비교를 위한 공통 정리. CHEESES는 프로젝트 기준 CHEESE로 통합."""
    cleaned = series.fillna("").astype(str).str.strip().str.upper()
    return cleaned.replace({"CHEESES": "CHEESE"})


def _require_columns(frame: pd.DataFrame, columns: Iterable[str], label: str) -> None:
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"{label}에 필요한 열이 없습니다: {sorted(missing)}")


@dataclass(frozen=True)
class CategoryTables:
    """유통기한 기준표에서 읽은 매핑·제외·최종 대상 테이블."""
    sub_mapping: pd.DataFrame
    excluded: pd.DataFrame
    eligible: pd.DataFrame


def load_category_tables(shelf_life_path: str | Path) -> CategoryTables:
    """category_shelf_life_v5.xlsx를 읽어 최종 분류 기준을 만든다.

    ``SUB 통합 매핑`` 시트에 선택 열 ``통합 COMMODITY``를 추가할 수 있다.
    이 열이 있으면 원본 Commodity까지 새 분류로 합친다. 열이 없으면 원본
    Commodity를 그대로 유지한다.
    """
    path = Path(shelf_life_path)
    sheet_names = pd.ExcelFile(path).sheet_names
    mapping = pd.read_excel(path, sheet_name="SUB 통합 매핑")
    excluded = (pd.read_excel(path, sheet_name="제외 항목")
                if "제외 항목" in sheet_names
                else pd.DataFrame(columns=["COMMODITY", "원본 SUB_COMMODITY"]))
    eligible = pd.read_excel(path, sheet_name="category 재분류")

    _require_columns(mapping, ["DEPARTMENT", "COMMODITY", "원본 SUB_COMMODITY", "통합 SUB_COMMODITY"], "SUB 통합 매핑")
    _require_columns(excluded, ["COMMODITY", "원본 SUB_COMMODITY"], "제외 항목")
    _require_columns(eligible, ["DEPARTMENT", "COMMODITY", "SUB_COMMODITY", "유통기한(일)"], "category 재분류")

    mapping_cols = ["DEPARTMENT", "COMMODITY", "원본 SUB_COMMODITY", "통합 SUB_COMMODITY"]
    if "통합 COMMODITY" in mapping.columns:
        mapping_cols.append("통합 COMMODITY")
    mapping = mapping[mapping_cols].copy()
    mapping = mapping.rename(columns={
        "DEPARTMENT": "department",
        "COMMODITY": "raw_commodity",
        "원본 SUB_COMMODITY": "raw_sub_commodity",
        "통합 SUB_COMMODITY": "mapped_sub_commodity",
        "통합 COMMODITY": "mapped_commodity",
    })
    if "mapped_commodity" not in mapping.columns:
        mapping["mapped_commodity"] = mapping["raw_commodity"]
    for col in ["department", "raw_commodity", "raw_sub_commodity", "mapped_commodity", "mapped_sub_commodity"]:
        mapping[col] = _text(mapping[col])
    mapping = mapping.drop_duplicates(["department", "raw_commodity", "raw_sub_commodity"], keep="last")

    excluded = excluded[["COMMODITY", "원본 SUB_COMMODITY"]].copy()
    excluded.columns = ["commodity", "raw_sub_commodity"]
    excluded["commodity"] = _text(excluded["commodity"])
    excluded["raw_sub_commodity"] = _text(excluded["raw_sub_commodity"])
    excluded = excluded.drop_duplicates()

    keep = eligible[["DEPARTMENT", "COMMODITY", "SUB_COMMODITY", "유통기한(일)"]].copy()
    keep.columns = ["department", "commodity", "sub_commodity", "shelf_life_days"]
    for col in ["department", "commodity", "sub_commodity"]:
        keep[col] = _text(keep[col])
    keep["shelf_life_days"] = pd.to_numeric(keep["shelf_life_days"], errors="coerce")
    keep = keep.loc[keep["shelf_life_days"].notna() & (keep["shelf_life_days"] > 0)]
    keep = keep.drop_duplicates(["department", "commodity", "sub_commodity"], keep="last")
    return CategoryTables(mapping, excluded, keep)


def apply_category_mapping(raw: pd.DataFrame, tables: CategoryTables) -> pd.DataFrame:
    """원본 Dunnhumby 분류를 최종 Commodity/Sub Commodity/유통기한으로 변환한다.

    결과에 없는 행은 유통기한이 정의되지 않았거나 '제외 항목'으로 지정된 항목이다.
    """
    _require_columns(
        raw,
        ["PRODUCT_ID", "product.DEPARTMENT", "product.COMMODITY_DESC", "product.SUB_COMMODITY_DESC"],
        "거래 데이터",
    )
    frame = raw.copy()
    frame["department"] = _text(frame["product.DEPARTMENT"])
    frame["raw_commodity"] = _text(frame["product.COMMODITY_DESC"])
    frame["raw_sub_commodity"] = _text(frame["product.SUB_COMMODITY_DESC"])

    # 먼저 기준표에서 제외한 원본 sub를 제거한다.
    excluded_index = pd.MultiIndex.from_frame(tables.excluded[["commodity", "raw_sub_commodity"]])
    raw_index = pd.MultiIndex.from_frame(frame[["raw_commodity", "raw_sub_commodity"]])
    frame = frame.loc[~raw_index.isin(excluded_index)].copy()

    frame = frame.merge(
        tables.sub_mapping,
        on=["department", "raw_commodity", "raw_sub_commodity"],
        how="left",
        validate="many_to_one",
    )
    frame["commodity"] = frame["mapped_commodity"].fillna(frame["raw_commodity"])
    frame["sub_commodity"] = frame["mapped_sub_commodity"].fillna(frame["raw_sub_commodity"])
    frame = frame.drop(columns=["mapped_commodity", "mapped_sub_commodity"])

    # 최종 기준표에 있는 식품·유통기한 행만 남긴다.
    frame = frame.merge(
        tables.eligible,
        on=["department", "commodity", "sub_commodity"],
        how="inner",
        validate="many_to_one",
    )
    return frame


def build_daily_history(raw: pd.DataFrame, tables: CategoryTables) -> pd.DataFrame:
    """거래 행을 상품×매장×일 관측치로 바꾸고, 새 분류체계를 붙인다.

    주의: 원본에는 재고·진열 여부가 없어서 '판매 0인 날'을 사실로 복원할 수 없다.
    따라서 이 함수는 실제 거래가 있는 날짜만 사용한다. 임의의 0 판매일 채우기는 하지 않는다.
    """
    _require_columns(raw, ["DAY", "STORE_ID", "PRODUCT_ID", "QUANTITY", "SALES_VALUE", "RETAIL_DISC"], "거래 데이터")
    mapped = apply_category_mapping(raw, tables)
    keys = ["DAY", "STORE_ID", "PRODUCT_ID", "department", "commodity", "sub_commodity", "shelf_life_days"]
    data = mapped[keys + ["QUANTITY", "SALES_VALUE", "RETAIL_DISC"]].copy()
    data["discount_amount"] = -pd.to_numeric(data["RETAIL_DISC"], errors="coerce")
    data["sales_value"] = pd.to_numeric(data["SALES_VALUE"], errors="coerce")
    data["quantity"] = pd.to_numeric(data["QUANTITY"], errors="coerce")
    data = data.loc[
        data["quantity"].gt(0)
        & data["sales_value"].gt(0)
        & data["discount_amount"].ge(0)
    ].copy()
    data["regular_value"] = data["sales_value"] + data["discount_amount"]
    daily = data.groupby(keys, as_index=False, dropna=False)[["quantity", "discount_amount", "regular_value"]].sum()
    daily = daily.loc[daily["regular_value"].gt(0)].copy()
    daily["discount_rate"] = (daily["discount_amount"] / daily["regular_value"]).clip(0, 0.95)
    daily["price_change"] = -np.log1p(-daily["discount_rate"])
    daily["weekday"] = (daily["DAY"].astype(int) - 1) % 7
    daily["week_no"] = ((daily["DAY"].astype(int) - 1) // 7) + 1
    return daily


def _fit_nb(frame: pd.DataFrame) -> dict:
    """음이항 GLM으로 할인 반응계수 β를 추정한다.

    종속변수는 상품×매장×일 판매수량이며, 할인율은 ``-log(1-discount_rate)``
    로 변환한다. 현재 데모 데이터에서 안정적으로 재현 가능한 사양은
    주차·요일 통제 ``C(week_no) + C(weekday)`` 이다. 상품·매장 고정효과는
    데이터가 커질 때 메모리 부담이 매우 커서 이 기본 파이프라인에는 넣지 않는다.
    """
    if len(frame) < 20 or frame["price_change"].nunique() < 2 or frame["quantity"].sum() <= 0:
        return {"beta": np.nan, "p_value": np.nan, "ci_low": np.nan, "ci_high": np.nan, "status": "not_estimable"}
    try:
        # 주차·요일에 따른 공통 계절성만 통제한다.
        formula = "quantity ~ price_change + C(week_no) + C(weekday)"
        result = smf.glm(
            formula,
            data=frame,
            family=sm.families.NegativeBinomial(alpha=1.0),
        ).fit(maxiter=100)
        beta = float(result.params["price_change"])
        p_value = float(result.pvalues["price_change"])
        ci_low, ci_high = result.conf_int().loc["price_change"].astype(float).tolist()
        return {"beta": beta, "p_value": p_value, "ci_low": ci_low, "ci_high": ci_high, "status": "ok"}
    except Exception as exc:  # 개별 품목 실패가 전체 파이프라인을 멈추지 않게 한다.
        return {"beta": np.nan, "p_value": np.nan, "ci_low": np.nan, "ci_high": np.nan, "status": f"fit_failed: {type(exc).__name__}"}


def _valid_beta(value: float) -> bool:
    return bool(np.isfinite(value) and BETA_MIN <= value <= BETA_MAX)


def _safe_commodity_beta(value: float) -> float:
    """Commodity β를 SDP가 반드시 쓸 수 있는 0~3 범위로 만든다.

    Sub β가 부적절하거나 표본이 부족하면 '추천 불가'로 끝내지 않고 이 값을
    사용한다. Commodity 회귀 자체가 실패한 극히 드문 경우에는 0으로 둔다.
    β=0이면 할인으로 수요 증가를 기대하지 않는다는 뜻이라 SDP가 할인하지 않는다.
    """
    if not np.isfinite(value):
        return 0.0
    return float(np.clip(value, BETA_MIN, BETA_MAX))


def estimate_discount_betas(daily: pd.DataFrame) -> pd.DataFrame:
    """그림의 선택 규칙으로 Sub Commodity별 최종 β를 만든다.

    * 전체≥180, 할인≥30, p<.05, raw Sub β가 0~3: raw Sub β 직접 사용
    * 그 외 모든 경우: 0~3으로 제한한 Commodity β 사용

    부분 풀링과 '추천 불가' 분기는 사용하지 않는다.
    """
    _require_columns(daily, ["commodity", "sub_commodity", "quantity", "discount_rate", "price_change"], "일별 이력")
    results: list[dict] = []

    # CHEESE 통합 후 Commodity 단위 기본 β를 먼저 추정한다.
    commodity_fits = {
        commodity: _fit_nb(group)
        for commodity, group in daily.groupby("commodity", sort=True)
    }

    for (department, commodity, sub), group in daily.groupby(["department", "commodity", "sub_commodity"], sort=True):
        n = len(group)
        n_discounted = int(group["discount_rate"].gt(0).sum())
        n_full_price = int(group["discount_rate"].eq(0).sum())
        raw = _fit_nb(group)
        parent = commodity_fits[commodity]
        parent_beta = _safe_commodity_beta(parent["beta"])

        final_beta, source = parent_beta, "commodity_fallback"
        direct_enough = n >= DIRECT_MIN_N and n_discounted >= DIRECT_MIN_DISCOUNTED

        if direct_enough and raw["p_value"] < 0.05 and _valid_beta(raw["beta"]):
            final_beta, source = float(raw["beta"]), "sub_direct"

        results.append({
            "department": department,
            "commodity": commodity,
            "sub_commodity": sub,
            "shelf_life_days": float(group["shelf_life_days"].iloc[0]),
            "n": n,
            "n_discounted": n_discounted,
            "n_full_price": n_full_price,
            "raw_sub_beta": raw["beta"],
            "sub_p_value": raw["p_value"],
            "sub_ci_low": raw["ci_low"],
            "sub_ci_high": raw["ci_high"],
            "commodity_beta": parent["beta"],
            "commodity_p_value": parent["p_value"],
            "final_beta": final_beta,
            "beta_source": source,
            "sub_fit_status": raw["status"],
            "commodity_fit_status": parent["status"],
            "demand_lift_at_10pct": np.expm1(final_beta * -np.log(0.9)),
        })
    return pd.DataFrame(results).sort_values(["commodity", "sub_commodity"]).reset_index(drop=True)


def run_beta_pipeline(raw_transactions: pd.DataFrame, shelf_life_path: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """사이트/Colab에서 쓸 한 번의 호출: (최종 β표, 전처리 일별 이력)을 반환한다."""
    tables = load_category_tables(shelf_life_path)
    daily = build_daily_history(raw_transactions, tables)
    beta_table = estimate_discount_betas(daily)
    return beta_table, daily


def beta_for_sdp(beta_table: pd.DataFrame, department: str, commodity: str, sub_commodity: str) -> float:
    """SDP가 사용할 최종 β를 안전하게 조회한다."""
    dept, comm, sub = _text(pd.Series([department, commodity, sub_commodity])).tolist()
    row = beta_table.loc[
        beta_table["department"].eq(dept)
        & beta_table["commodity"].eq(comm)
        & beta_table["sub_commodity"].eq(sub)
    ]
    if row.empty:
        raise ValueError("유통기한 기준표에 없는 상품입니다.")
    beta = float(row.iloc[0]["final_beta"])
    return _safe_commodity_beta(beta)

