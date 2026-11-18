#!/usr/bin/env python3
"""
3단계: trans-prod 일별 패널 구축 + 다중 시점(1~7일 후) 피처 + 누수 테스트

[VS Code 사용법]
- 이 파일을 SCM_Project 폴더 바로 아래(data 폴더와 같은 위치)에 두고 ▶ 실행
- 필요 패키지: pip install pandas numpy openpyxl pyarrow
- 첫 실행은 엑셀을 읽느라 2~3분 걸리고, 이후에는 data/cache/ 의 캐시를 써서 빠릅니다.

[하는 일]
 1) 신선 범위 필터  (팀에서 확정한 품목 목록 FRESH_COMMODITIES 기준)
    → 목록에 있는데 데이터에 없는 이름은 경고로 알려 줍니다 (오타·표기 차이 확인용)
    → reports/fresh_scope.csv 에 품목별 포함/제외 표를 저장합니다.
 2) 매장 합산 → 상품 × 일 집계 (정가 = (SALES_VALUE - RETAIL_DISC) / QUANTITY)
 3) 무판매일을 0으로 채운 일별 패널 (데이터 전체에 거래가 없는 날은 0이 아니라 결측 처리)
 4) 학습 구간 데이터만으로 핵심 상품 선정, 나머지는 세부품목별 '기타' 시계열로 묶음
 5) h = 1~7 일 후 예측용 피처 (h일 후를 예측할 때는 h일 전까지의 정보만 사용)
 6) 누수 테스트: 기준일 이후 데이터를 무작위로 바꿔도 피처가 변하지 않는지 assert

[산출물]
 data/cache/panel.parquet            : 일별 패널 (시계열 × 일)
 data/cache/features_h{1..7}.parquet : 시점별 학습용 테이블
 reports/fresh_scope.csv             : 신선 범위 포함/제외 표
 reports/series_meta.csv             : 시계열 목록 (핵심/기타, 계층 경로, 학습 구간 판매일 수 등)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

# ============================== 설정 ==============================
PROJECT_DIR = Path(__file__).resolve().parent
RAW_XLSX = PROJECT_DIR / "data" / "trans-prod.xlsx"
CACHE_DIR = PROJECT_DIR / "data" / "cache"
REPORT_DIR = PROJECT_DIR / "reports"

# 신선 범위: 팀에서 확정한 품목(COMMODITY_DESC) 목록
FRESH_COMMODITIES = [
    # 유제품·계란
    "FLUID MILK PRODUCTS", "CHEESE", "CHEESES", "YOGURT",
    "EGGS", "MILK BY-PRODUCTS", "MISC. DAIRY",
    # 농산물
    "APPLES", "BROCCOLI/CAULIFLOWER", "CARROTS", "CITRUS", "HERBS",
    "MELONS", "MUSHROOMS", "ONIONS", "ORGANICS FRUIT & VEGETABLES",
    "POTATOES", "TOMATOES", "TROPICAL FRUIT", "VALUE ADDED FRUIT",
    "VALUE ADDED VEGETABLES", "VEGETABLES - ALL OTHERS",
]

# 학습 구간 끝 (핵심 상품 선정은 이 날까지의 데이터만 사용)
# 나중에 rolling-origin 평가를 할 때 '가장 이른 평가 시작일 - 1' 보다 크면 안 됩니다.
SELECTION_END_DAY = 568            # DAY 1~711 중 약 80%
CORE_MIN_SALE_RATIO = 0.14         # 학습 구간 일수 대비 판매일 비율 (전체 710일 기준 100일과 같은 비율)

HORIZONS = range(1, 8)             # 1~7일 후
ROLL_WINDOWS = [7, 28]
SEED = 42
# ==================================================================

C_DEPT, C_COM, C_SUB = "product.DEPARTMENT", "product.COMMODITY_DESC", "product.SUB_COMMODITY_DESC"


def log(msg: str) -> None:
    print(msg, flush=True)


# ----------------------------------------------------------------------------- 1. 로드·필터
def load_raw() -> pd.DataFrame:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / "trans_prod_raw.parquet"
    if cache.exists() and (not RAW_XLSX.exists() or cache.stat().st_mtime > RAW_XLSX.stat().st_mtime):
        log(f"캐시 사용: {cache.name}")
        return pd.read_parquet(cache)
    if not RAW_XLSX.exists():
        raise FileNotFoundError(f"원본 엑셀 또는 전처리용 원본 캐시가 필요합니다: {RAW_XLSX}")
    log("엑셀 읽는 중... (첫 실행만 2~3분)")
    df = pd.read_excel(RAW_XLSX)
    df.to_parquet(cache, index=False)
    return df


def fresh_filter(df: pd.DataFrame) -> pd.DataFrame:
    names = df[C_COM].astype(str).str.strip()
    keep = names.isin(FRESH_COMMODITIES)

    present = set(names.unique())
    missing = [c for c in FRESH_COMMODITIES if c not in present]
    if missing:
        log(f"⚠️ 목록에 있지만 데이터에 없는 품목 {len(missing)}개 (무시됨): {missing}")
    else:
        log("목록의 품목이 모두 데이터에 존재합니다.")

    scope = (df.assign(포함=keep)
               .groupby([C_DEPT, C_COM], as_index=False)
               .agg(행수=("QUANTITY", "size"), 판매량=("QUANTITY", "sum"), 포함=("포함", "first"))
               .sort_values(["포함", "판매량"], ascending=[False, False]))
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    scope.to_csv(REPORT_DIR / "fresh_scope.csv", index=False, encoding="utf-8-sig")
    log("\n[신선 범위: 품목별 포함 여부] (reports/fresh_scope.csv)")
    log(scope.to_string(index=False))
    log(f"→ 포함 행 {keep.sum():,} / 전체 {len(df):,} ({100 * keep.mean():.1f}%)")
    return df[keep].copy()


# ----------------------------------------------------------------------------- 2·3. 집계·패널
def build_panel(raw: pd.DataFrame, fresh: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    days = np.arange(raw["DAY"].min(), raw["DAY"].max() + 1)
    gap_days = sorted(int(d) for d in set(days) - set(raw["DAY"].unique()))   # 전체 데이터에 거래가 하나도 없는 날
    log(f"\n기간: DAY {days[0]}~{days[-1]} ({len(days)}일), 전체 거래가 없는 날: {gap_days}")

    # 계층 경로 (같은 세부품목 이름이 여러 품목에 걸쳐 있으므로 전체 경로로 키를 만든다)
    fresh["path"] = fresh[C_DEPT] + " > " + fresh[C_COM] + " > " + fresh[C_SUB]
    multi = fresh.groupby("PRODUCT_ID")["path"].nunique()
    if (multi > 1).any():
        log(f"⚠️ 계층 경로가 2개 이상인 상품 {int((multi > 1).sum())}개 → 가장 많이 팔린 경로로 고정")
    prod_path = (fresh.groupby(["PRODUCT_ID", "path", C_COM], as_index=False)["QUANTITY"].sum()
                      .sort_values("QUANTITY", ascending=False)
                      .drop_duplicates("PRODUCT_ID")[["PRODUCT_ID", "path", C_COM]]
                      .rename(columns={C_COM: "commodity"}))

    # 매장 합산 상품 × 일 집계
    daily = (fresh.groupby(["PRODUCT_ID", "DAY"], as_index=False)
                  .agg(qty=("QUANTITY", "sum"), sales=("SALES_VALUE", "sum"),
                       disc=("RETAIL_DISC", "sum"), n_households=("household_key", "nunique")))
    pos = daily["qty"] > 0
    daily["shelf_price"] = np.where(pos, (daily["sales"] - daily["disc"]) / daily["qty"].where(pos), np.nan)
    gross = daily["sales"] - daily["disc"]
    daily["disc_rate"] = np.where(gross > 0, -daily["disc"] / gross.where(gross > 0), np.nan)

    # 핵심 상품 선정 (학습 구간만 사용)
    sel_days = SELECTION_END_DAY - days[0] + 1 - sum(d <= SELECTION_END_DAY for d in gap_days)
    tr = daily[(daily["DAY"] <= SELECTION_END_DAY) & pos]
    sale_days = tr.groupby("PRODUCT_ID")["DAY"].nunique()
    core_ids = set(sale_days[sale_days >= CORE_MIN_SALE_RATIO * sel_days].index)
    log(f"핵심 상품 기준: 학습 구간 {sel_days}일 중 {CORE_MIN_SALE_RATIO:.0%} 이상 = {int(np.ceil(CORE_MIN_SALE_RATIO * sel_days))}일 이상 판매")

    daily = daily.merge(prod_path, on="PRODUCT_ID", how="left")
    daily["is_core"] = daily["PRODUCT_ID"].isin(core_ids)
    daily["series_id"] = np.where(daily["is_core"], "P_" + daily["PRODUCT_ID"].astype(str), "OTHER | " + daily["path"])

    # 시계열 × 일로 재집계 (기타는 여러 상품 합산, 가격은 상품이 섞여 의미가 없으므로 결측)
    agg = (daily.groupby(["series_id", "DAY"], as_index=False)
                .agg(qty=("qty", "sum"), sales=("sales", "sum"), disc=("disc", "sum"),
                     n_households=("n_households", "sum")))
    meta = (daily.groupby("series_id", as_index=False)
                 .agg(path=("path", "first"), commodity=("commodity", "first"), is_core=("is_core", "first"),
                      product_id=("PRODUCT_ID", lambda s: s.iloc[0] if s.nunique() == 1 else np.nan),
                      n_products=("PRODUCT_ID", "nunique")))
    pos = agg["qty"] > 0
    agg = agg.merge(meta[["series_id", "is_core"]], on="series_id")
    agg["shelf_price"] = np.where(pos & agg["is_core"], (agg["sales"] - agg["disc"]) / agg["qty"].where(pos), np.nan)
    gross = agg["sales"] - agg["disc"]
    agg["disc_rate"] = np.where(agg["is_core"] & (gross > 0), -agg["disc"] / gross.where(gross > 0), np.nan)

    # 무판매일 0 채우기: 각 시계열의 첫 판매일부터 마지막 날까지
    first = agg.groupby("series_id")["DAY"].min()
    idx = [(sid, d) for sid, f in first.items() for d in days if d >= f]
    panel = (pd.DataFrame(idx, columns=["series_id", "DAY"])
               .merge(agg[["series_id", "DAY", "qty", "shelf_price", "disc_rate", "n_households"]],
                      on=["series_id", "DAY"], how="left"))
    panel["qty"] = panel["qty"].fillna(0.0)
    panel["n_households"] = panel["n_households"].fillna(0)
    panel.loc[panel["DAY"].isin(gap_days), ["qty", "n_households"]] = np.nan   # 데이터 공백일은 0이 아님

    # 전체 매장 일별 방문 가구 수 (신선 필터 전 전체 거래 기준)
    traffic = raw.groupby("DAY")["household_key"].nunique().reindex(days)
    panel = panel.merge(traffic.rename("traffic").rename_axis("DAY").reset_index(), on="DAY", how="left")
    panel = panel.merge(meta[["series_id", "path", "commodity", "is_core"]], on="series_id", how="left")
    panel = panel.sort_values(["series_id", "DAY"]).reset_index(drop=True)

    # 메타 정보 (학습 구간 판매일 수, 판매량)
    tr_p = panel[panel["DAY"] <= SELECTION_END_DAY]
    meta = meta.merge(tr_p.groupby("series_id").agg(train_sale_days=("qty", lambda s: int((s > 0).sum())),
                                                   train_qty=("qty", "sum")).reset_index(),
                      on="series_id", how="left")
    last_sale = tr_p[tr_p["qty"] > 0].groupby("series_id")["DAY"].max()
    meta["last_sale_day_train"] = meta["series_id"].map(last_sale)
    meta["first_day"] = meta["series_id"].map(first)
    return panel, meta


# ----------------------------------------------------------------------------- 5. 다중 시점 피처
def make_features(panel: pd.DataFrame, h: int) -> pd.DataFrame:
    """target 일(DAY)의 qty를 예측. 모든 피처는 DAY - h 이전 정보만 사용."""
    p = panel
    g = p.groupby("series_id", sort=False)
    out = p[["series_id", "DAY", "path", "commodity", "is_core", "qty"]].rename(columns={"qty": "target"}).copy()
    out["h"] = h

    def shifted(col: str, k: int) -> pd.Series:
        return g[col].shift(k)

    # 수량 lag: h ~ h+6 일 전, 그리고 '같은 요일' (7의 배수 중 h 이상인 가장 작은 값)
    for k in range(h, h + 7):
        out[f"lag_{k - h}"] = shifted("qty", k)          # 이름은 '예측 시점 기준 며칠 전'
    out["lag_same_dow"] = shifted("qty", 7 * int(np.ceil(h / 7)))

    # 이동평균·0 비율·변동성 (예측 시점 DAY-h 에서 끝나는 창)
    q_sh = shifted("qty", h)
    is_zero = (p["qty"] == 0).astype(float).where(p["qty"].notna())
    z_sh = is_zero.groupby(p["series_id"], sort=False).shift(h)
    for w in ROLL_WINDOWS:
        out[f"rmean_{w}"] = q_sh.groupby(p["series_id"], sort=False).transform(lambda s: s.rolling(w, min_periods=1).mean())
        out[f"rstd_{w}"] = q_sh.groupby(p["series_id"], sort=False).transform(lambda s: s.rolling(w, min_periods=2).std())
        out[f"zero_ratio_{w}"] = z_sh.groupby(p["series_id"], sort=False).transform(lambda s: s.rolling(w, min_periods=1).mean())

    # 마지막 판매 이후 경과일 (예측 시점 기준)
    last_sale = p["DAY"].where(p["qty"] > 0).groupby(p["series_id"], sort=False).ffill()
    out["days_since_sale"] = (p["DAY"] - last_sale).groupby(p["series_id"], sort=False).shift(h)

    # 가격: 예측 시점까지 마지막으로 관측된 정가, 최근 28일 평균 대비 비율, 마지막 할인율
    price_ff = p["shelf_price"].groupby(p["series_id"], sort=False).ffill()
    price_sh = price_ff.groupby(p["series_id"], sort=False).shift(h)
    out["last_price"] = price_sh
    out["rel_price_28"] = price_sh / price_sh.groupby(p["series_id"], sort=False).transform(
        lambda s: s.rolling(28, min_periods=1).mean())
    disc_ff = p["disc_rate"].groupby(p["series_id"], sort=False).ffill()
    out["last_disc_rate"] = disc_ff.groupby(p["series_id"], sort=False).shift(h)

    # 전체 방문 가구 수 (예측 시점 기준)
    out["traffic_lag"] = shifted("traffic", h)
    out["traffic_rmean_7"] = out["traffic_lag"].groupby(p["series_id"], sort=False).transform(
        lambda s: s.rolling(7, min_periods=1).mean())

    # 달력: 실제 요일 위상은 아직 미확정 → 0~6 인덱스만 (target 일 기준, 미래여도 미리 아는 정보)
    out["dow_idx"] = (out["DAY"] - 1) % 7
    return out


# ----------------------------------------------------------------------------- 6. 누수 테스트
def leakage_test(panel: pd.DataFrame, h: int, cutoff: int) -> None:
    rng = np.random.default_rng(SEED)
    base = make_features(panel, h)
    pert = panel.copy()
    fut = pert["DAY"] > cutoff
    pert.loc[fut, "qty"] = rng.integers(0, 50, fut.sum()).astype(float)
    pert.loc[fut, "shelf_price"] = rng.uniform(0.1, 20, fut.sum())
    pert.loc[fut, "disc_rate"] = rng.uniform(0, 1, fut.sum())
    pert.loc[fut, "traffic"] = rng.integers(1, 3000, fut.sum())
    alt = make_features(pert, h)
    rows = base["DAY"] <= cutoff + h          # 이 행들의 피처는 cutoff 이전 정보만 써야 함
    feat_cols = [c for c in base.columns if c not in ("series_id", "DAY", "path", "commodity", "is_core", "target", "h")]
    for c in feat_cols:
        a, b = base.loc[rows, c].to_numpy(dtype=float), alt.loc[rows, c].to_numpy(dtype=float)
        assert np.allclose(a, b, equal_nan=True), f"누수 발견: h={h}, 피처 {c}"
    log(f"  누수 테스트 통과 (h={h}, 기준일 {cutoff}, 피처 {len(feat_cols)}개)")


# ----------------------------------------------------------------------------- main
def main() -> None:
    raw = load_raw()
    fresh = fresh_filter(raw)
    panel, meta = build_panel(raw, fresh)

    meta.to_csv(REPORT_DIR / "series_meta.csv", index=False, encoding="utf-8-sig")
    panel.to_parquet(CACHE_DIR / "panel.parquet", index=False)

    core, tail = meta[meta["is_core"]], meta[~meta["is_core"]]
    test = panel[panel["DAY"] > SELECTION_END_DAY]
    tr = panel[panel["DAY"] <= SELECTION_END_DAY]
    log("\n[패널 요약]")
    log(f"- 핵심 상품 시계열: {len(core):,}개 / 기타(세부품목별) 시계열: {len(tail):,}개 (기타에 묶인 상품 {int(tail['n_products'].sum()):,}개)")
    log(f"- 핵심 상품의 판매량 비중: 학습 구간 {100 * tr.loc[tr['is_core'], 'qty'].sum() / tr['qty'].sum():.1f}% / "
        f"평가 구간 {100 * test.loc[test['is_core'], 'qty'].sum() / test['qty'].sum():.1f}%")
    log(f"- 패널 크기: {len(panel):,}행, 그중 0인 날 비율: 핵심 {100 * (panel.loc[panel['is_core'], 'qty'] == 0).mean():.1f}% / "
        f"기타 {100 * (panel.loc[~panel['is_core'], 'qty'] == 0).mean():.1f}%")
    stale = core[core["last_sale_day_train"] < SELECTION_END_DAY - 56]
    if len(stale):
        log(f"⚠️ 학습 구간 마지막 8주 동안 한 번도 안 팔린 핵심 상품 {len(stale)}개 (단종 가능성 → series_meta.csv 확인)")
    late = core[core["first_day"] > 1 + 0.5 * SELECTION_END_DAY]
    if len(late):
        log(f"참고: 학습 구간 후반부에 처음 등장한 핵심 상품 {len(late)}개 (이력이 짧음)")

    log("\n[다중 시점 피처 생성 + 누수 테스트]")
    for h in HORIZONS:
        feats = make_features(panel, h)
        feats = feats[feats["target"].notna()]
        feats.to_parquet(CACHE_DIR / f"features_h{h}.parquet", index=False)
        log(f"- h={h}: {len(feats):,}행 저장")
        leakage_test(panel, h, cutoff=SELECTION_END_DAY)
    log("\n완료! data/cache/, reports/ 를 확인하세요.")


if __name__ == "__main__":
    main()
