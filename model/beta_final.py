# 팀원(황혜영) 최종 할인 β 파이프라인 v3(경량) — 원본: docs/teammate_v3/discount_beta_pipeline_v3.py
# 사이트의 기존 discount_beta_pipeline.py(이력 정리 도우미)와 이름이 겹치지 않도록 beta_final.py로 둔다.
# 아래 내용은 원본과 동일하다(수정 금지, 갱신 시 원본을 통째로 다시 복사).
"""신선식품 할인 반응계수(beta) 산출 파이프라인 - 경량 운영 버전.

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
# 0은 SDP에서 '할인에 수요 반응이 전혀 없음'이 된다. 본 프로젝트의 운영 규칙은
# 0/음수 Sub 추정치를 그대로 쓰지 않고, 상위 Commodity의 양수 β로 대체한다.
BETA_MIN, BETA_MAX = 0.0, 3.0
POSITIVE_BETA_MIN = 1e-6
DEFAULT_POSITIVE_BETA = 1.0

# 과거에 추정해 둔 Commodity β는 '현재 Sub 회귀가 음수/0이거나 Commodity 회귀도
# 음수일 때'만 쓰는 안정화 prior다. 매 실행마다 Sub β와 Commodity β는 새 거래데이터로
# 다시 추정하며, 이 표는 실행 중 Excel을 읽지 않기 때문에 재현 가능하다.
# CHEESES는 프로젝트의 최종 명칭 CHEESE로 통합한다.
COMMODITY_BETA_PRIOR = {
    "APPLES": 1.532271,
    "BANANA": 1.583520,
    "BROCCOLI/CAULIFLOWER": 0.660662,
    "CARROTS": 1.799119,
    "CHEESE": 0.855747,
    "CITRUS": 2.244534,
    "EGGS": 2.661751,
    "FLUID MILK PRODUCTS": 2.522602,
    "HERBS": 0.319556,
    "MELONS": 2.232094,
    "MILK BY-PRODUCTS": 1.016199,
    "MUSHROOMS": 1.0,
    "ONIONS": 1.816410,
    "ORGANICS FRUIT & VEGETABLES": 0.713190,
    "POTATOES": 1.816410,
    "TOMATOES": 1.816410,
    "TROPICAL FRUIT": 1.583520,
    "VALUE ADDED FRUIT": 1.816410,
    "VALUE ADDED VEGETABLES": 1.816410,
    "VEGETABLES - ALL OTHERS": 1.816410,
}

# category_shelf_life_v5(3)/(4)의 한글 통합명과 영문 최종 분류명을 맞추는 규칙.
# 왼쪽은 SUB 통합 매핑 시트에서 나오는 값, 오른쪽은 category 재분류 시트의 기준명이다.
# 양파 노란양파는 요청대로 VEGETABLES - ALL OTHERS가 아니라 ONIONS로 통합한다.
FINAL_NAME_ALIASES = {
    ("PRODUCE", "MUSHROOMS", "생버섯"): ("MUSHROOMS", "MUSHROOMS"),
    ("PRODUCE", "ONIONS", "양파"): ("ONIONS", "ONIONS YELLOW (BULK&BAG)"),
    ("PRODUCE", "ONIONS", "파·쪽파"): ("ONIONS", "GREEN ONIONS"),
    ("PRODUCE", "POTATOES", "감자"): ("POTATOES", "POTATO"),
    ("PRODUCE", "POTATOES", "고구마·얌"): ("POTATOES", "SWEET POTATO"),
    ("PRODUCE", "TOMATOES", "토마토"): ("TOMATOES", "TOMATO"),
    ("PRODUCE", "VALUE ADDED FRUIT", "매장절단제품"): ("VALUE ADDED FRUIT", "IN-STORE CUT PRODUCTS"),
    ("PRODUCE", "VALUE ADDED VEGETABLES", "매장절단제품"): ("VALUE ADDED VEGETABLES", "IN-STORE CUT PRODUCTS"),
    ("PRODUCE", "VEGETABLES - ALL OTHERS", "ONIONS YELLOW (BULK&BAG)"): ("ONIONS", "ONIONS YELLOW (BULK&BAG)"),
    ("PRODUCE", "ORGANICS FRUIT & VEGETABLES", "ORGANIC ONIONS"): ("ONIONS", "ORGANIC ONIONS"),
}


def _text(series: pd.Series) -> pd.Series:
    """분류값 비교를 위한 공통 정리.

    CHEESES→CHEESE, BANNANA/BANANAS→BANANA로 통일한다. 즉 유통기한 기준표,
    β 결과, SDP 조회가 모두 같은 영문 최종명을 사용한다.
    """
    cleaned = series.fillna("").astype(str).str.strip().str.upper()
    return cleaned.replace({"CHEESES": "CHEESE", "BANNANA": "BANANA", "BANANAS": "BANANA"})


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

    # SUB 통합 매핑에 '통합 COMMODITY' 열이 없어도 프로젝트의 영문 최종 taxonomy로
    # 이동시킨다. (예: VEGETABLES - ALL OTHERS의 노란양파 → ONIONS)
    alias_key = list(zip(mapping["department"], mapping["mapped_commodity"], mapping["mapped_sub_commodity"]))
    alias_target = [FINAL_NAME_ALIASES.get(key, (comm, sub)) for key, comm, sub in zip(alias_key, mapping["mapped_commodity"], mapping["mapped_sub_commodity"])]
    mapping[["mapped_commodity", "mapped_sub_commodity"]] = pd.DataFrame(alias_target, index=mapping.index)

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

    # category 재분류 표에 Banana가 BANNANA로 적혀 있어도 코드 내부에서는 BANANA로
    # 사용한다. 원본 TROPICAL FRUIT/BANANAS 거래가 이 기준으로 들어오도록 매핑한다.
    banana = pd.DataFrame([{
        "department": "PRODUCE", "commodity": "BANANA", "sub_commodity": "BANANA", "shelf_life_days": 3.0
    }])
    if not ((keep["department"] == "PRODUCE") & (keep["commodity"] == "BANANA") & (keep["sub_commodity"] == "BANANA")).any():
        keep = pd.concat([keep, banana], ignore_index=True)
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

    # Banana가 원본에서 TROPICAL FRUIT/BANANAS로 들어와도 최종 표의 BANANA/BANANA와
    # 결합한다. 여기서는 원본 표기를 강제 변경하지 않고 최종 운영 분류만 표준화한다.
    banana_mask = (
        frame["department"].eq("PRODUCE")
        & frame["raw_commodity"].eq("TROPICAL FRUIT")
        & frame["raw_sub_commodity"].isin(["BANANA", "BANANAS", "BANNANA"])
    )
    frame.loc[banana_mask, ["commodity", "sub_commodity"]] = ["BANANA", "BANANA"]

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


def _fit_nb_fast(frame: pd.DataFrame) -> dict:
    """경량 음이항 GLM으로 할인 반응계수 β를 추정한다.

    회귀식은 ``log(E[quantity]) = α + β·[-log(1-discount_rate)]`` 이다.
    이전 버전의 주차·요일 더미를 제거하고 formula API 대신 수치 행렬 API를 사용한다.
    따라서 한 번의 회귀가 훨씬 가볍고, β는 SDP의 할인 반응 입력값으로만 쓴다.
    """
    if len(frame) < 20 or frame["price_change"].nunique() < 2 or frame["quantity"].sum() <= 0:
        return {"beta": np.nan, "p_value": np.nan, "ci_low": np.nan, "ci_high": np.nan, "status": "not_estimable"}
    try:
        x = sm.add_constant(frame[["price_change"]].astype(float), has_constant="add")
        result = sm.GLM(
            frame["quantity"].astype(float),
            x,
            family=sm.families.NegativeBinomial(alpha=1.0),
        ).fit(maxiter=100)
        beta = float(result.params["price_change"])
        p_value = float(result.pvalues["price_change"])
        ci_low, ci_high = result.conf_int().loc["price_change"].astype(float).tolist()
        return {"beta": beta, "p_value": p_value, "ci_low": ci_low, "ci_high": ci_high, "status": "ok"}
    except Exception as exc:  # 개별 품목 실패가 전체 파이프라인을 멈추지 않게 한다.
        return {"beta": np.nan, "p_value": np.nan, "ci_low": np.nan, "ci_high": np.nan, "status": f"fit_failed: {type(exc).__name__}"}


def _valid_beta(value: float) -> bool:
    """Sub β 직접 사용 가능 조건: 음수와 0은 제외하고 3 이하만 허용."""
    return bool(np.isfinite(value) and POSITIVE_BETA_MIN < value <= BETA_MAX)


def _safe_commodity_beta(commodity: str, current_value: float) -> tuple[float, str]:
    """항상 0보다 크고 3 이하인 Commodity fallback β를 반환한다.

    음수 β를 abs()로 양수화하지 않는다. 할인에 역반응했다는 추정치를
    '할인 반응이 크다'로 뒤집는 오류이기 때문이다. 대신 순서는 다음과 같다.
    1) 이번 거래 데이터에서 재추정한 양수 Commodity β
    2) 사전에 검증해 둔 양수 Commodity prior
    3) 모든 정보가 없을 때만 보수적 전역 기본값 1.0
    """
    if _valid_beta(current_value):
        return float(np.clip(current_value, POSITIVE_BETA_MIN, BETA_MAX)), "commodity_fallback"
    prior = COMMODITY_BETA_PRIOR.get(commodity)
    if _valid_beta(prior):
        return float(prior), "commodity_prior_fallback"
    return DEFAULT_POSITIVE_BETA, "global_prior_fallback"


def estimate_discount_betas(daily: pd.DataFrame) -> pd.DataFrame:
    """그림의 선택 규칙으로 Sub Commodity별 최종 β를 만든다.

    * Commodity β는 Commodity별로 1회씩만 경량 회귀한다.
    * 전체≥180, 할인≥30인 Sub만 추가 회귀한다.
    * p<.05, raw Sub β가 0~3: raw Sub β 직접 사용
    * 그 외 모든 경우: 양수 Commodity β(또는 prior)를 사용한다.

    부분 풀링과 '추천 불가' 분기는 사용하지 않는다.
    """
    _require_columns(daily, ["commodity", "sub_commodity", "quantity", "discount_rate", "price_change"], "일별 이력")
    results: list[dict] = []

    # CHEESE 통합 후 Commodity 단위 기본 β를 먼저 추정한다.
    commodity_fits = {
        commodity: _fit_nb_fast(group)
        for commodity, group in daily.groupby("commodity", sort=True)
    }

    for (department, commodity, sub), group in daily.groupby(["department", "commodity", "sub_commodity"], sort=True):
        n = len(group)
        n_discounted = int(group["discount_rate"].gt(0).sum())
        n_full_price = int(group["discount_rate"].eq(0).sum())
        direct_enough = n >= DIRECT_MIN_N and n_discounted >= DIRECT_MIN_DISCOUNTED
        # 표본 조건을 못 채운 Sub에는 회귀를 아예 수행하지 않는다.
        # 기존 버전의 가장 큰 실행시간 병목을 제거한 부분이다.
        raw = (_fit_nb_fast(group) if direct_enough else {
            "beta": np.nan, "p_value": np.nan, "ci_low": np.nan, "ci_high": np.nan,
            "status": "skipped_low_sample",
        })
        parent = commodity_fits[commodity]
        parent_beta, source = _safe_commodity_beta(commodity, parent["beta"])
        final_beta = parent_beta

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


def load_beta_table(path: str | Path) -> pd.DataFrame:
    """미리 산출해 저장한 최종 β표를 읽는다.

    실시간 SDP 호출에서는 회귀를 다시 하지 않고 이 함수로 읽은 표를 사용한다.
    CSV와 Excel(.xlsx) 모두 지원하며, final_beta가 0<β≤3 범위를 벗어나면 즉시 오류를 낸다.
    """
    path = Path(path)
    table = pd.read_excel(path) if path.suffix.lower() in {".xlsx", ".xls"} else pd.read_csv(path)
    _require_columns(table, ["department", "commodity", "sub_commodity", "final_beta"], "β 결과표")
    table = table.copy()
    for col in ["department", "commodity", "sub_commodity"]:
        table[col] = _text(table[col])
    table["final_beta"] = pd.to_numeric(table["final_beta"], errors="coerce")
    invalid = ~table["final_beta"].map(_valid_beta)
    if invalid.any():
        raise ValueError("β 결과표에 0 이하 또는 3 초과 final_beta가 있습니다.")
    return table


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
    # final_beta는 위 선택 규칙을 거친 값이다. 마지막 방어선도 0<β≤3로 유지한다.
    return float(np.clip(beta if _valid_beta(beta) else DEFAULT_POSITIVE_BETA, POSITIVE_BETA_MIN, BETA_MAX))

