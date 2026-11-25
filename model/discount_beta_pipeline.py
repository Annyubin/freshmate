"""과거 판매·할인 이력을 표준 형식으로 정리하고 β 표에서 SDP용 계수를 조회한다.

β 추정 자체는 제공받은 NB2 추정기(merchant_discount_beta.py)가 담당한다.
"""

from dataclasses import dataclass
import re

import numpy as np
import pandas as pd


ALIASES = {
    "date": ("date", "day", "DAY", "날짜"),
    "product_id": ("product_id", "PRODUCT_ID", "item", "item_id", "상품코드"),
    "store_id": ("store_id", "STORE_ID", "store", "매장코드"),
    "quantity": ("quantity", "QUANTITY", "demand", "units", "판매량"),
    "discount_rate": ("discount_rate", "disc_rate", "discount", "할인율"),
    "retail_disc": ("retail_disc", "RETAIL_DISC", "소매할인액"),
    "sales_value": ("sales_value", "SALES_VALUE", "매출액"),
    "commodity": ("commodity", "COMMODITY_DESC", "product.COMMODITY_DESC", "카테고리"),
    "sub_commodity": ("sub_commodity", "SUB_COMMODITY_DESC", "product.SUB_COMMODITY_DESC", "세부카테고리"),
}


@dataclass(frozen=True)
class ColumnMapping:
    """업로드 컬럼명을 표준 판매·할인 이력 필드에 연결한다."""

    date: str
    product_id: str
    store_id: str
    quantity: str
    commodity: str
    sub_commodity: str
    discount_rate: str | None = None
    sales_value: str | None = None
    retail_disc: str | None = None


def normalize_category(value):
    """분류 이름의 공백·대소문자를 통일하고 CHEESES를 CHEESE로 합친다."""
    text = re.sub(r"\s+", " ", str(value).strip()).upper()
    return "CHEESE" if text == "CHEESES" else text


def infer_mapping(frame, explicit=None):
    """컬럼 별칭에서 매핑을 추론하고 빠진 필드를 이해하기 쉽게 알린다."""
    explicit = explicit or {}
    found = {}
    for field, aliases in ALIASES.items():
        column = explicit.get(field) or next((name for name in aliases if name in frame.columns), None)
        if column is not None:
            if column not in frame.columns:
                raise ValueError(f"{field}에 지정한 컬럼 '{column}'이 데이터에 없습니다.")
            found[field] = column
    required = ("date", "product_id", "store_id", "quantity", "commodity", "sub_commodity")
    missing = [field for field in required if field not in found]
    if missing:
        raise ValueError("β 추정에 필요한 컬럼이 없습니다: " + ", ".join(missing))
    if "discount_rate" not in found and not {"sales_value", "retail_disc"}.issubset(found):
        raise ValueError("할인율 컬럼 또는 SALES_VALUE와 RETAIL_DISC 컬럼이 필요합니다.")
    return ColumnMapping(**found)


def prepare_discount_history(frame, mapping=None, cutoff=None):
    """거래 이력을 상품·매장·일 단위로 합치고 할인율을 0~0.90으로 제한한다."""
    if frame.empty:
        raise ValueError("β를 추정할 과거 판매 이력이 비어 있습니다.")
    mapping = mapping if isinstance(mapping, ColumnMapping) else infer_mapping(frame, mapping)
    data = pd.DataFrame({key: frame[getattr(mapping, key)] for key in
                         ("date", "product_id", "store_id", "quantity", "commodity", "sub_commodity")})
    data["quantity"] = pd.to_numeric(data["quantity"], errors="coerce").fillna(0).clip(lower=0)
    data["commodity"] = data["commodity"].map(normalize_category)
    data["sub_commodity"] = data["sub_commodity"].map(normalize_category)
    if data[["date", "product_id", "store_id"]].isna().any().any():
        raise ValueError("날짜·상품 ID·매장 ID에는 빈 값이 있으면 안 됩니다.")
    if mapping.discount_rate:
        discount = pd.to_numeric(frame[mapping.discount_rate], errors="coerce")
        if discount.dropna().gt(1).any():
            discount = discount / 100
    else:
        sales = pd.to_numeric(frame[mapping.sales_value], errors="coerce")
        retail = pd.to_numeric(frame[mapping.retail_disc], errors="coerce")
        regular = sales - retail
        discount = (-retail / regular.where(regular > 0)).fillna(0)
    data["discount_rate"] = discount.fillna(0).clip(0, 0.90).to_numpy()
    numeric_day = pd.to_numeric(data["date"], errors="coerce")
    if not pd.api.types.is_datetime64_any_dtype(data["date"]) and numeric_day.notna().all():
        data["date"] = numeric_day.astype(int)
        data["week"] = ((data["date"] - 1) // 7).astype(str)
        data["weekday"] = ((data["date"] - 1) % 7).astype(str)
        if cutoff is not None:
            data = data.loc[data["date"] <= int(cutoff)].copy()
    else:
        data["date"] = pd.to_datetime(data["date"], errors="coerce")
        if data["date"].isna().any():
            raise ValueError("날짜 컬럼을 일자 또는 정수 day로 해석할 수 없습니다.")
        if cutoff is not None:
            data = data.loc[data["date"] <= pd.Timestamp(cutoff)].copy()
        data["week"] = data["date"].dt.strftime("%G-%V")
        data["weekday"] = data["date"].dt.weekday.astype(str)
    if data.empty:
        raise ValueError("예측 기준일 이전의 β 추정 이력이 없습니다.")
    keys = ["date", "product_id", "store_id", "commodity", "sub_commodity", "week", "weekday"]
    data["weight"] = data["quantity"].clip(lower=1)
    data["weighted_discount"] = data["weight"] * data["discount_rate"]
    daily = data.groupby(keys, as_index=False, dropna=False).agg(
        quantity=("quantity", "sum"), weighted_discount=("weighted_discount", "sum"),
        weight=("weight", "sum"))
    daily["discount_rate"] = (daily["weighted_discount"] / daily["weight"]).clip(0, 0.90)
    daily["price_change"] = -np.log1p(-daily["discount_rate"])
    daily = daily.drop(columns=["weighted_discount", "weight"])
    daily.attrs["warnings"] = ["판매가 0인 날짜가 원본에 없으면 β가 편향될 수 있습니다. 누락 날짜를 확인하세요."]
    return daily


def elasticity_for_sdp(beta_table, commodity, sub_commodity):
    """β 표에서 상품의 최종 계수를 조회하고 사용 불가면 명시적으로 실패한다."""
    commodity, sub_commodity = normalize_category(commodity), normalize_category(sub_commodity)
    row = beta_table.loc[beta_table["commodity"].eq(commodity)
                         & beta_table["sub_commodity"].eq(sub_commodity)]
    if row.empty or row.iloc[0]["beta_source"] == "unavailable":
        raise ValueError(f"{commodity}/{sub_commodity}: β 추정 불가")
    value = float(row.iloc[0]["final_beta"])
    if not np.isfinite(value) or not 0 <= value <= 3:
        raise ValueError(f"{commodity}/{sub_commodity}: β 추정 불가")
    return value
