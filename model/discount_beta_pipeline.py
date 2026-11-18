"""과거 판매·할인 이력에서 Sub Commodity별 음이항 할인 반응계수를 추정한다."""

from dataclasses import dataclass
import re

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import minimize
from scipy.stats import norm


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
    data["weighted_discount"] = data["quantity"].clip(lower=1) * data["discount_rate"]
    daily = data.groupby(keys, as_index=False, dropna=False).agg(
        quantity=("quantity", "sum"), weighted_discount=("weighted_discount", "sum"),
        weight=("quantity", lambda values: values.clip(lower=1).sum()))
    daily["discount_rate"] = (daily["weighted_discount"] / daily["weight"]).clip(0, 0.90)
    daily["price_change"] = -np.log1p(-daily["discount_rate"])
    daily = daily.drop(columns=["weighted_discount", "weight"])
    daily.attrs["warnings"] = ["판매가 0인 날짜가 원본에 없으면 β가 편향될 수 있습니다. 누락 날짜를 확인하세요."]
    return daily


def _design_matrix(part):
    """할인 변화량과 상품·주차·요일 고정 효과의 희소 설계행렬을 만든다."""
    n = len(part)
    columns = [sparse.csr_matrix(np.ones((n, 1))),
               sparse.csr_matrix(part["price_change"].to_numpy(dtype=float).reshape(-1, 1))]
    for field in ("product_id", "week", "weekday"):
        codes, categories = pd.factorize(part[field].astype(str), sort=True)
        if len(categories) > 1:
            mask = codes > 0
            columns.append(sparse.csr_matrix((np.ones(mask.sum()),
                                               (np.arange(n)[mask], codes[mask] - 1)),
                                              shape=(n, len(categories) - 1)))
    return sparse.hstack(columns, format="csr")


def _fit_negative_binomial(part):
    """음이항 로그 연결 회귀를 적합하고 할인 계수의 표준오차·p값을 구한다."""
    n = len(part)
    discounted = int((part["discount_rate"] > 0).sum())
    result = {"n_obs": n, "n_discount": discounted, "n_regular": n - discounted,
              "raw_beta": np.nan, "se": np.nan, "p_value": np.nan}
    if n < 20 or discounted < 3 or n - discounted < 3 or part["price_change"].nunique() < 2:
        return result
    X = _design_matrix(part)
    if X.shape[1] >= n - 2:
        return result
    y = part["quantity"].to_numpy(dtype=float)
    mean = max(float(y.mean()), 0.01)
    alpha = float(np.clip((y.var() - mean) / (mean * mean), 0.01, 10))
    ridge = np.r_[0.0, 0.0, np.full(X.shape[1] - 2, 0.05)]
    def objective(theta):
        eta = np.clip(X @ theta, -20, 20)
        mu = np.exp(eta)
        loss = np.sum((y + 1 / alpha) * np.log1p(alpha * mu) - y * eta)
        gradient = np.asarray(X.T @ ((mu - y) / (1 + alpha * mu))).ravel()
        return float(loss + 0.5 * np.dot(ridge * theta, theta)), gradient + ridge * theta
    start = np.zeros(X.shape[1])
    start[0] = np.log(mean)
    fit = minimize(objective, start, jac=True, method="L-BFGS-B", options={"maxiter": 120, "ftol": 1e-8})
    if not np.isfinite(fit.x[1]):
        return result
    mu = np.exp(np.clip(X @ fit.x, -20, 20))
    weights = np.sqrt(mu / (1 + alpha * mu))
    fisher = (X.multiply(weights[:, None]).T @ X.multiply(weights[:, None])).toarray()
    fisher.flat[::len(fisher) + 1] += ridge + 1e-8
    se = float(np.sqrt(max(np.linalg.pinv(fisher)[1, 1], 0)))
    beta = float(fit.x[1])
    result.update(raw_beta=beta, se=se, p_value=float(2 * norm.sf(abs(beta / se))) if se > 0 else 1.0)
    return result


def estimate_discount_betas(history, targets=None):
    """Sub 직접·EB 부분 풀링·Commodity 대체 규칙으로 최종 β 표를 만든다."""
    required = {"commodity", "sub_commodity", "quantity", "discount_rate", "price_change",
                "product_id", "week", "weekday"}
    if missing := required - set(history.columns):
        raise ValueError("β 추정용 표준 이력 컬럼이 없습니다: " + ", ".join(sorted(missing)))
    pairs = (sorted(set(targets)) if targets is not None else
             sorted(set(zip(history["commodity"], history["sub_commodity"]))))
    commodities = {commodity for commodity, _ in pairs}
    commodity_fit = {name: _fit_negative_binomial(history.loc[history["commodity"] == name])
                     for name in commodities}
    rows = []
    for commodity, sub in pairs:
        part = history.loc[(history["commodity"] == commodity) & (history["sub_commodity"] == sub)]
        sub_fit = _fit_negative_binomial(part)
        group_fit = commodity_fit[commodity]
        raw, se, p = sub_fit["raw_beta"], sub_fit["se"], sub_fit["p_value"]
        prior = group_fit["raw_beta"]
        valid_prior = np.isfinite(prior) and 0 <= prior <= 3
        enough = sub_fit["n_obs"] >= 180 and sub_fit["n_discount"] >= 30
        minimum = (sub_fit["n_obs"] >= 20 and sub_fit["n_discount"] >= 3
                   and sub_fit["n_regular"] >= 3)
        if enough and np.isfinite(p) and p < 0.05 and np.isfinite(raw) and 0 <= raw <= 3:
            final, source, weight = raw, "sub_direct", 1.0
        elif not enough and minimum and np.isfinite(raw) and valid_prior:
            weight = (sub_fit["n_obs"] / (sub_fit["n_obs"] + 180)) / (1 + (se / 0.5) ** 2)
            final, source = weight * raw + (1 - weight) * prior, "empirical_bayes"
        elif valid_prior:
            final, source, weight = prior, "commodity", 0.0
        else:
            final, source, weight = np.nan, "unavailable", np.nan
        if not np.isfinite(final) or not 0 <= final <= 3:
            final, source = (prior, "commodity") if valid_prior else (np.nan, "unavailable")
        rows.append({"commodity": commodity, "sub_commodity": sub, "final_beta": final,
                     "beta_source": source, "source": source, "raw_sub_beta": raw,
                     "commodity_beta": prior, "sub_se": se, "sub_p_value": p,
                     "n_obs": sub_fit["n_obs"], "n_discount": sub_fit["n_discount"],
                     "eb_weight": weight})
    return pd.DataFrame(rows)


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
