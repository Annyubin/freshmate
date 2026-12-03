"""과거 할인 이력의 β, 미래 기본 수요, 현재 재고를 SDP 할인 계산에 연결한다."""

import numpy as np
import pandas as pd
from scipy.stats import poisson

from discount_beta_pipeline import normalize_category, prepare_discount_history
from discount_beta_adapter import estimate_discount_betas
from model_b_sdp import SDPDynamicMarkdown


_LAST_BETA_TABLE = None
REQUIRED_FORECAST = {"date", "store_id", "product_id", "q_base"}
REQUIRED_INVENTORY = {"store_id", "product_id", "current_inventory", "remaining_shelf_life", "price"}
REQUIRED_METADATA = {"product_id", "commodity", "sub_commodity", "shelf_life_days"}


def _require_columns(frame, required, label):
    """단계별 필수 컬럼을 검증하고 누락된 이름을 한국어 오류에 표시한다."""
    if not isinstance(frame, pd.DataFrame):
        raise ValueError(f"{label}은 pandas DataFrame이어야 합니다.")
    if missing := required - set(frame.columns):
        raise ValueError(f"{label}에 필요한 컬럼이 없습니다: {', '.join(sorted(missing))}")
    if frame.empty:
        raise ValueError(f"{label}이 비어 있습니다.")


def _forecast_frame(frame):
    """미래 실제값 유입을 차단하고 상품·매장별 일별 q_base를 정렬한다."""
    _require_columns(frame, REQUIRED_FORECAST, "미래 수요예측 결과")
    forbidden = {"actual", "actual_demand", "future_actual", "future_quantity",
                 "quantity", "demand", "sales", "sales_value", "target"}
    if leaked := forbidden & {str(col).lower() for col in frame.columns}:
        raise ValueError("미래 수요예측 입력에 실제 판매·수요 컬럼을 넣을 수 없습니다: " + ", ".join(sorted(leaked)))
    future = frame[list(REQUIRED_FORECAST)].copy()
    future["q_base"] = pd.to_numeric(future["q_base"], errors="coerce")
    if future["q_base"].isna().any() or (future["q_base"] < 0).any():
        raise ValueError("q_base는 0 이상의 수치여야 합니다.")
    future["store_id"] = future["store_id"].astype(str)
    future["product_id"] = future["product_id"].astype(str)
    numeric = pd.to_numeric(future["date"], errors="coerce")
    if numeric.notna().all():
        future["date"] = numeric.astype(int)
    else:
        future["date"] = pd.to_datetime(future["date"], errors="coerce")
        if future["date"].isna().any():
            raise ValueError("예측 날짜를 해석할 수 없습니다.")
    if future.duplicated(["store_id", "product_id", "date"]).any():
        raise ValueError("미래 예측에 같은 매장·상품·날짜가 중복되어 있습니다.")
    return future.sort_values(["store_id", "product_id", "date"])


def _input_tables(inventory, metadata):
    """현재 재고·가격과 품목 분류·유통기한을 검증해 합친다."""
    _require_columns(inventory, REQUIRED_INVENTORY, "현재 재고 입력")
    _require_columns(metadata, REQUIRED_METADATA, "상품 메타데이터")
    stock = inventory.copy()
    meta = metadata.copy()
    for part in (stock, meta):
        part["product_id"] = part["product_id"].astype(str)
    stock["store_id"] = stock["store_id"].astype(str)
    if stock.duplicated(["store_id", "product_id"]).any():
        raise ValueError("현재 재고 입력에 매장·상품 중복이 있습니다.")
    if meta["product_id"].duplicated().any():
        raise ValueError("상품 메타데이터에 상품 ID 중복이 있습니다.")
    for key in ("current_inventory", "remaining_shelf_life", "price"):
        stock[key] = pd.to_numeric(stock[key], errors="coerce")
    if "recent_discount_rate" in stock:   # recent discount level already inside the forecast (0–0.9)
        stock["recent_discount_rate"] = pd.to_numeric(stock["recent_discount_rate"], errors="coerce").fillna(0.0).clip(0.0, 0.9)
    if "disposal_cost_rate" in stock:
        stock["disposal_cost_rate"] = pd.to_numeric(stock["disposal_cost_rate"], errors="coerce")
        if stock["disposal_cost_rate"].isna().any() or not stock["disposal_cost_rate"].between(0, 0.3).all():
            raise ValueError("폐기비용 비율은 정가 대비 0~30%여야 합니다.")
    meta["shelf_life_days"] = pd.to_numeric(meta["shelf_life_days"], errors="coerce")
    if (stock[["current_inventory", "remaining_shelf_life", "price"]].isna().any().any()
            or (stock["current_inventory"] < 0).any() or (stock["price"] <= 0).any()
            or (stock["remaining_shelf_life"] < 1).any() or (meta["shelf_life_days"] < 1).any()):
        raise ValueError("현재 재고는 0 이상, 남은 유통기한·정가는 양수여야 합니다.")
    if ((stock["current_inventory"] % 1 != 0).any() or (stock["remaining_shelf_life"] % 1 != 0).any()
            or (meta["shelf_life_days"] % 1 != 0).any()):
        raise ValueError("재고 수량과 유통기한은 정수여야 합니다.")
    meta["commodity"] = meta["commodity"].map(normalize_category)
    meta["sub_commodity"] = meta["sub_commodity"].map(normalize_category)
    return stock.merge(meta, on="product_id", validate="many_to_one")


def expected_inventory_paths(model, inventory):
    """Expected stock left after each remaining day, from today's stock, for two policies:
    never discount, and follow the SDP policy. Last value = expected waste (matches W)."""
    grid = np.arange(model.I_max + 1)
    paths = {}
    for name, use_policy in (("no_discount", False), ("sdp", True)):
        dist = np.zeros(model.I_max + 1)
        dist[min(int(inventory), model.I_max)] = 1.0
        path = [float(inventory)]
        for t in range(model.L, 0, -1):
            nxt = np.zeros_like(dist)
            for stock in np.nonzero(dist > 1e-12)[0]:
                if stock == 0:
                    nxt[0] += dist[0]
                    continue
                rate = float(model.policy[t, stock]) if use_policy else 0.0
                pmf = poisson.pmf(grid[:stock], model.demand_mean(t, rate))
                nxt[stock - grid[:stock]] += dist[stock] * pmf
                nxt[0] += dist[stock] * max(0.0, 1.0 - pmf.sum())
            dist = nxt
            path.append(round(float(grid @ dist), 3))
        paths[name] = path
    return paths


def run_dynamic_discount_pipeline(historical_sales_df, future_forecast_df,
                                  current_inventory_df, product_metadata_df,
                                  refresh_beta=True, beta_table=None):
    """기준일 이전 β 추정 → 미래 q_base → SDP → 할인·이익·품절 위험을 반환한다."""
    global _LAST_BETA_TABLE
    future = _forecast_frame(future_forecast_df)
    current = _input_tables(current_inventory_df, product_metadata_df)
    joined = future.merge(current, on=["store_id", "product_id"], validate="many_to_one")
    if len(joined) != len(future):
        raise ValueError("모든 미래 예측 행에 현재 재고·상품 메타데이터가 필요합니다.")
    if beta_table is not None:
        local_beta_table = beta_table.copy()
    elif refresh_beta:
        first_date = future["date"].min()
        cutoff = first_date - 1 if isinstance(first_date, (int, np.integer)) else first_date - pd.Timedelta(days=1)
        history = prepare_discount_history(historical_sales_df, cutoff=cutoff)
        targets = {(row.commodity, row.sub_commodity) for row in current.itertuples(index=False)}
        _LAST_BETA_TABLE = estimate_discount_betas(history, targets=targets)
        local_beta_table = _LAST_BETA_TABLE.copy()
    elif _LAST_BETA_TABLE is None:
        raise ValueError("저장된 β 표가 없습니다. 먼저 refresh_beta=True로 실행하세요.")
    else:
        local_beta_table = _LAST_BETA_TABLE.copy()
    rows = []
    for (store, product), part in joined.groupby(["store_id", "product_id"], sort=False):
        part = part.sort_values("date")
        first = part.iloc[0]
        life = int(first["remaining_shelf_life"])
        curve = part["q_base"].to_numpy(dtype=float)
        if not len(curve):
            raise ValueError(f"{store}/{product}: 미래 기본 수요가 없습니다.")
        match = local_beta_table.loc[local_beta_table["commodity"].eq(first["commodity"])
                                     & local_beta_table["sub_commodity"].eq(first["sub_commodity"])]
        beta = pd.to_numeric(match.iloc[0]["final_beta"], errors="coerce") if not match.empty else np.nan
        source = match.iloc[0]["beta_source"] if not match.empty else "unavailable"
        inventory = int(first["current_inventory"])
        price = float(first["price"])
        cost_rate = float(first.get("cost_rate", 0.6)) if pd.notna(first.get("cost_rate", 0.6)) else 0.6
        disposal_cost_rate = float(first.get("disposal_cost_rate", 0.05))
        cost = price * cost_rate * inventory
        common = {"date": first["date"], "store_id": store, "product_id": product,
                  "commodity": first["commodity"], "sub_commodity": first["sub_commodity"],
                  "q_base": float(curve[0]), "q_by_day": curve.tolist(),
                  "current_inventory": inventory, "remaining_shelf_life": life,
                  "price": price, "cost_rate_assumption": cost_rate,
                  "disposal_cost_rate": disposal_cost_rate,
                  "final_beta": float(beta) if np.isfinite(beta) else np.nan,
                  "beta_source": source}
        if inventory == 0:
            rows.append({**common, "recommended_discount_rate": 0.0, "recommended_discount_percent": 0,
                         "expected_value": 0.0, "gain_vs_no_discount": 0.0,
                         "value_by_discount": {"0%": 0.0}, "stockout_risk_percent": 100.0,
                         "status": "out_of_stock", "message": "현재 재고가 0개여서 할인 대상이 없습니다."})
            continue
        if not np.isfinite(beta) or not 0 <= beta <= 3:
            rows.append({**common, "recommended_discount_rate": np.nan,
                         "recommended_discount_percent": np.nan, "expected_value": np.nan,
                         "gain_vs_no_discount": np.nan, "value_by_discount": {},
                         "stockout_risk_percent": np.nan, "status": "beta_unavailable",
                         "message": "β 추정 불가: 할인 추천을 표시하지 않습니다."})
            continue
        # The demand forecast already contains the recent discount level (model input last_disc_rate),
        # so divide that lift out before the SDP applies its own: base = forecast × (1 − recent)^β.
        recent = float(first.get("recent_discount_rate", 0.0) or 0.0)
        recent = recent if np.isfinite(recent) else 0.0
        factor = float((1.0 - recent) ** beta)
        forecast_curve = curve
        curve = curve * factor
        common = {**common, "q_base": float(curve[0]), "q_by_day": curve.tolist(),
                  "forecast_q_by_day": forecast_curve.tolist(), "recent_discount_rate": round(recent, 4),
                  "base_demand_factor": round(factor, 4)}
        model = SDPDynamicMarkdown(curve, life, local_beta_table, first["commodity"],
                                   first["sub_commodity"], price=price,
                                   disposal_cost=disposal_cost_rate, I_max=inventory).solve()
        decision = model.decide(life, inventory)
        paths = expected_inventory_paths(model, inventory)
        demand = sum(model.q_by_day[life - t] * model.freshness(t) for t in range(life, 0, -1))
        risk = float(100 * poisson.sf(inventory - 1, demand))
        rows.append({**common, "recommended_discount_rate": decision.discount_rate,
                     "recommended_discount_percent": decision.discount_percent,
                     "expected_value": round(decision.expected_value - cost, 3),
                     "gain_vs_no_discount": decision.gain_vs_no_discount,
                     "value_by_discount": {key: round(value - cost, 3)
                                           for key, value in decision.value_by_discount.items()},
                     "sales_by_discount": decision.sales_by_discount,
                     "waste_by_discount": decision.waste_by_discount,
                     "inventory_path_no_discount": paths["no_discount"],
                     "inventory_path_sdp": paths["sdp"],
                     "stockout_risk_percent": round(risk, 1), "status": "ok",
                     "message": (f"정가 기준 남은 기간 예상 수요 {demand:.1f}개, 현재 재고 {inventory}개; "
                                 f"품절 위험 {risk:.1f}%입니다.")})
    result = pd.DataFrame(rows)
    result.attrs["beta_table"] = local_beta_table
    return result
