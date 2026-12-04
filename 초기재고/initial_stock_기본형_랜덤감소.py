#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# [기본형] 숫자(기본값)만 변경한 파일 — 평균 그대로 (k=0)
"""
신선식품 제품별 초기재고량 · 재발주 주기 자동 설정 파이프라인
=================================================================

규칙
----
1) 기준일수 W (유통기한 가중치)
     W = SL            (SL <= 7, SL = 유통기한 일수)
     W = 7             (SL >  7)
2) 초기재고량
     일별 판매량 d_t (판매 없는 영업일은 0으로 채움) 를 최근일 기준으로 W일씩 끊어
     블록 k 의 합 B_k = Σ_{t∈k} d_t 를 구한 뒤 전체 평균:
         S_raw = (1/K) Σ_k B_k          (= W × 평균 일판매량)
         S     = ceil(S_raw + safety_k · std(B_k))     (safety_k 기본 0 → 요구사항 그대로)
     · 블록 평균(일 평균) = B_k / W 도 함께 출력 (avg_daily_demand)
     · W일이 안 되는 가장 오래된 잔여 구간은 버림 (불완전 블록이 평균을 끌어내리는 것 방지)
3) 재발주
     재발주 주기 = W일, 리드타임 < 1일 → 발주 당일 입고 (Order-up-to S 정책)
         발주량_t = max(S − 현재 유효재고_t, 0),  t = start + k·W
4) 어떤 자료든 동작하도록
     · CSV / XLSX / XLS / Parquet / Pickle / ZIP(내부 파일 지정 가능 "a.zip::b.csv") 입력
     · 컬럼 자동 탐지(한글/영문 동의어) + CLI 수동 지정
     · 날짜형(YYYY-MM-DD 등) 또는 정수 일차(DAY) 모두 지원
     · 예측결과형 데이터(origin/h 열 존재) → 가장 짧은 h 만 사용해 중복 제거
     · 유통기한: ①데이터 내 유통기한 열 → ②제품별 매핑파일 → ③키워드 규칙(CSV) → ④기본값
     · 사전 검증(결측·음수·형변환 실패·휴무일 등) 결과를 리포트로 출력

사용 예
-------
  python initial_stock.py trans-prod.xlsx -o result.xlsx
  python initial_stock.py "forecast.zip::예측모델의 결과만/forecast.csv" \
         --meta "forecast.zip::예측모델의 결과만/series_info.csv" -o result_fc.xlsx
  python initial_stock.py sales.csv --product-col 상품코드 --date-col 판매일 --qty-col 수량 \
         --shelf-life-map my_shelf_life.csv --backtest-days 28
"""
from __future__ import annotations

import argparse
import io
import json
import math
import re
import sys
import zipfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DEFAULT_RULES = HERE / "shelf_life_rules.csv"
MAX_WINDOW = 7

# --------------------------------------------------------------------------- #
# 0. 설정
# --------------------------------------------------------------------------- #
@dataclass
class Config:
    product_col: Optional[str] = None
    date_col: Optional[str] = None
    qty_col: Optional[str] = None
    store_col: Optional[str] = None
    shelf_life_col: Optional[str] = None
    category_cols: Optional[list] = None
    group_by_store: bool = False          # True → (매장, 제품) 단위로 계산
    rules_path: Optional[str] = str(DEFAULT_RULES)
    shelf_life_map: Optional[str] = None  # 제품ID,유통기한 매핑 파일
    default_shelf_life: int = 7
    max_window: int = MAX_WINDOW
    history_start: str = "first_sale"     # first_sale | global
    lookback_days: Optional[int] = None   # 최근 N 영업일만 사용 (None=전체)
    drop_closed_days: bool = True         # 전 제품 판매 0인 날(휴무) 달력에서 제외
    clip_negative: bool = True            # 반품(음수 수량) 0으로 클립
    safety_k: float = 0.0                 # S = mean + k·std (기본 0)
    safety_k_by_window: Optional[dict] = None   # {W: k} 기준일수별 안전재고 가중치 (없으면 safety_k)
    rounding: str = "ceil"                # ceil | round | floor | none
    plan_start: Optional[str] = None      # 계획 시작일(초기재고 투입일). None=데이터 마지막날+1
    schedule_horizon: int = 28            # 재발주 일정 출력 기간(일)
    backtest_days: int = 0                # >0 이면 마지막 N 영업일로 검증 시뮬레이션
    sheet: Optional[str] = None
    meta: Optional[str] = None            # 제품 메타(카테고리) 파일
    halve_frac: float = 0.5               # 무작위로 초기재고를 깎을 제품 비율 (0=사용 안 함, 0.5=전체 제품의 50%)
    halve_cut_min: float = 0.3            # 감소율 하한 (0.3 = 30% 감소)
    halve_cut_max: float = 0.6            # 감소율 상한 (0.6 = 60% 감소). 제품마다 [min, max] 균등분포로 따로 추첨
    halve_seed: Optional[int] = None      # 난수 시드 (None=자동 생성 후 리포트·settings에 기록)


# --------------------------------------------------------------------------- #
# 1. 입력 로딩
# --------------------------------------------------------------------------- #
def _read_bytes_table(raw: bytes, name: str, sheet=None) -> pd.DataFrame:
    ext = Path(name).suffix.lower()
    if ext in (".csv", ".txt", ".tsv"):
        sep = "\t" if ext == ".tsv" else None
        for enc in ("utf-8-sig", "cp949", "euc-kr", "latin1"):
            try:
                return pd.read_csv(io.BytesIO(raw), sep=sep, engine="python" if sep is None else "c",
                                   encoding=enc)
            except UnicodeDecodeError:
                continue
        raise ValueError(f"인코딩을 판별할 수 없습니다: {name}")
    if ext in (".xlsx", ".xlsm", ".xls"):
        return pd.read_excel(io.BytesIO(raw), sheet_name=sheet or 0)
    if ext == ".parquet":
        return pd.read_parquet(io.BytesIO(raw))
    if ext in (".pkl", ".pickle"):
        return pd.read_pickle(io.BytesIO(raw))
    if ext == ".json":
        return pd.read_json(io.BytesIO(raw))
    raise ValueError(f"지원하지 않는 형식: {name}")


def load_table(path: str, sheet=None) -> pd.DataFrame:
    """'a.csv' / 'a.xlsx' / 'a.zip' / 'a.zip::내부/경로.csv' 모두 지원"""
    if "::" in path:
        zpath, member = path.split("::", 1)
    else:
        zpath, member = path, None
    if zpath.lower().endswith(".zip"):
        with zipfile.ZipFile(zpath) as zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            def _name(i):  # 한글 파일명 cp437 깨짐 복원
                try:
                    return i.filename.encode("cp437").decode("utf-8")
                except Exception:
                    return i.filename
            if member:
                cand = [i for i in infos if _name(i) == member or i.filename == member
                        or _name(i).endswith(member)]
                if not cand:
                    raise FileNotFoundError(f"ZIP 안에 {member} 없음. 목록: {[_name(i) for i in infos]}")
                info = cand[0]
            else:  # 가장 큰 표 파일 (csv 우선)
                tables = [i for i in infos if Path(_name(i)).suffix.lower() in
                          (".csv", ".xlsx", ".xls", ".parquet", ".tsv")]
                tables.sort(key=lambda i: (Path(_name(i)).suffix.lower() != ".csv", -i.file_size))
                info = tables[0]
            return _read_bytes_table(zf.read(info), _name(info), sheet)
    return _read_bytes_table(Path(zpath).read_bytes(), zpath, sheet)


# --------------------------------------------------------------------------- #
# 2. 스키마 자동 탐지
# --------------------------------------------------------------------------- #
SYN = {
    "product": ["product_id", "productid", "sku", "sku_id", "item_id", "itemid", "series_id", "goods_id",
                "상품코드", "상품id", "제품코드", "제품id", "품목코드", "상품번호", "item", "product", "상품명", "제품명"],
    "date": ["target_date", "target_day", "date", "sales_date", "sale_date", "transaction_date", "order_date",
             "ds", "day", "날짜", "일자", "판매일", "판매일자", "거래일", "거래일자", "매출일"],
    "qty": ["quantity", "qty", "sales_qty", "sale_qty", "units", "unit_sales", "volume", "actual", "demand",
            "판매량", "판매수량", "수량", "출고량", "sales"],
    "store": ["store_id", "storeid", "store", "shop_id", "branch", "매장", "매장코드", "점포", "점포코드", "지점"],
    "shelf": ["shelf_life_days", "shelf_life", "shelflife", "expiry_days", "유통기한", "유통기한일수", "소비기한"],
    "category": ["department", "commodity_desc", "sub_commodity_desc", "category", "commodity", "path",
                 "class", "subclass", "카테고리", "대분류", "중분류", "소분류", "품목", "품목명",
                 "product_name", "item_name", "상품명", "제품명", "description", "desc"],
    "horizon": ["h", "horizon"],
}
EXCLUDE_QTY = ("value", "amount", "price", "금액", "매출액", "가격", "disc")


def _norm(c: str) -> str:
    c = str(c).split(".")[-1]                      # 'product.BRAND' → 'BRAND'
    return re.sub(r"[^0-9a-z가-힣_]", "", c.lower())


def _find(cols, keys, exclude=(), taken=()):
    nmap = {c: _norm(c) for c in cols if c not in taken}
    for k in keys:                                  # 1) 정확히 일치
        for c, n in nmap.items():
            if n == k and not any(e in n for e in exclude):
                return c
    for k in keys:                                  # 2) 포함
        if len(k) < 3:
            continue
        for c, n in nmap.items():
            if k in n and not any(e in n for e in exclude) and not n.startswith("origin"):
                return c
    return None


def detect_schema(df: pd.DataFrame, cfg: Config) -> dict:
    cols = list(df.columns)
    sch = {}
    sch["product"] = cfg.product_col or _find(cols, SYN["product"])
    # 중복 열(예: PRODUCT_ID 와 product.PRODUCT_ID) 중 첫 번째 사용
    sch["date"] = cfg.date_col or _find(cols, SYN["date"], exclude=("origin",), taken=[sch["product"]])
    sch["qty"] = cfg.qty_col or _find(cols, SYN["qty"], exclude=EXCLUDE_QTY,
                                      taken=[sch["product"], sch["date"]])
    sch["store"] = cfg.store_col or _find(cols, SYN["store"])
    sch["shelf"] = cfg.shelf_life_col or _find(cols, SYN["shelf"])
    sch["horizon"] = _find(cols, SYN["horizon"]) if any(_norm(c).startswith("origin") for c in cols) else None
    if cfg.category_cols:
        sch["category"] = cfg.category_cols
    else:
        used = {sch[k] for k in ("product", "date", "qty", "store", "shelf")}
        cats = []
        for c in cols:
            n = _norm(c)
            if c in used or df[c].dtype.kind in "iufb":
                continue
            if any(k == n or (len(k) >= 4 and k in n) for k in SYN["category"]):
                cats.append(c)
        # 동일 내용 중복 열 제거
        sch["category"] = cats
    missing = [k for k in ("product", "date", "qty") if not sch[k]]
    if missing:
        raise ValueError(f"필수 컬럼 탐지 실패: {missing}. --product-col/--date-col/--qty-col 로 지정하세요. "
                         f"컬럼 목록: {cols}")
    return sch


# --------------------------------------------------------------------------- #
# 3. 정제 + 검증
# --------------------------------------------------------------------------- #
def clean_and_validate(df: pd.DataFrame, sch: dict, cfg: Config):
    rep = []
    add = lambda item, val, note="": rep.append({"check": item, "value": val, "note": note})
    add("input_rows", len(df))
    add("schema", json.dumps({k: v for k, v in sch.items()}, ensure_ascii=False))

    d = df.copy()
    # 예측결과형: 같은 대상일이 여러 origin에서 반복 → 최소 h 행만
    if sch.get("horizon"):
        hmin = d[sch["horizon"]].min()
        before = len(d)
        d = d[d[sch["horizon"]] == hmin]
        add("forecast_format_dedup", before - len(d), f"{sch['horizon']}=={hmin} 행만 사용")

    # 수량
    q = pd.to_numeric(d[sch["qty"]], errors="coerce")
    add("qty_non_numeric_or_null", int(q.isna().sum()), "제거")
    neg = int((q < 0).sum())
    add("qty_negative", neg, "0으로 클립" if cfg.clip_negative else "그대로 사용")
    if cfg.clip_negative:
        q = q.clip(lower=0)
    d["_qty"] = q

    # 날짜 → 정수 일차
    raw = d[sch["date"]]
    is_int_day = pd.api.types.is_numeric_dtype(raw)
    if is_int_day:
        day = pd.to_numeric(raw, errors="coerce")
        d["_day"] = day
        date_origin = None
    else:
        dt = pd.to_datetime(raw, errors="coerce")
        if dt.isna().mean() > 0.5:                   # 형식 지정 재시도
            dt = pd.to_datetime(raw.astype(str), errors="coerce", format="mixed", dayfirst=False)
        date_origin = dt.min().normalize()
        d["_day"] = (dt.dt.normalize() - date_origin).dt.days
    add("date_type", "integer_day" if is_int_day else f"datetime (DAY0={date_origin.date()})")
    add("date_parse_fail", int(d["_day"].isna().sum()), "제거")

    # 제품키
    d["_prod"] = d[sch["product"]].astype(str).str.strip()
    add("product_null", int(d[sch["product"]].isna().sum()), "제거")
    d = d[d[sch["product"]].notna() & d["_qty"].notna() & d["_day"].notna()].copy()
    d["_day"] = d["_day"].astype(int)
    if cfg.group_by_store and sch.get("store"):
        d["_key"] = d[sch["store"]].astype(str) + "|" + d["_prod"]
    else:
        d["_key"] = d["_prod"]
    add("rows_after_clean", len(d))
    add("n_keys", d["_key"].nunique(), "(매장,제품)" if cfg.group_by_store else "제품")
    add("day_range", f"{d['_day'].min()} ~ {d['_day'].max()}")
    return d, rep, date_origin


# --------------------------------------------------------------------------- #
# 4. 유통기한 부여
# --------------------------------------------------------------------------- #
def load_rules(path):
    if not path or not Path(path).exists():
        return []
    r = pd.read_csv(path).sort_values("priority")
    return [(int(x.priority), re.compile(str(x.pattern), re.I), int(x.shelf_life_days),
             int(x.is_fresh), str(x.note)) for x in r.itertuples()]


def assign_shelf_life(d: pd.DataFrame, sch: dict, cfg: Config, meta: Optional[pd.DataFrame]):
    # 제품별 설명 텍스트
    prod = d.groupby("_key", sort=False).agg(_prod=("_prod", "first")).reset_index()
    cat_cols = list(sch["category"])
    if cat_cols:
        first = d.groupby("_key", sort=False)[cat_cols].first().reset_index()
        prod = prod.merge(first, on="_key", how="left")
    if meta is not None:
        mkey = _find(meta.columns, [_norm(sch["product"])] + SYN["product"])
        mcats = [c for c in meta.columns if c != mkey and not pd.api.types.is_numeric_dtype(meta[c]) and
                 any(k == _norm(c) or (len(k) >= 4 and k in _norm(c)) for k in SYN["category"])]
        m = meta[[mkey] + mcats].drop_duplicates(mkey).copy()
        m[mkey] = m[mkey].astype(str).str.strip()
        m.columns = [mkey] + [f"meta.{c}" for c in mcats]
        prod = prod.merge(m, left_on="_prod", right_on=mkey, how="left").drop(columns=[mkey])
        cat_cols += [f"meta.{c}" for c in mcats]
    text_cols = cat_cols + ["_prod"]
    prod["category_text"] = prod[text_cols].astype(str).replace("nan", "").agg(" | ".join, axis=1).str.upper()

    prod["shelf_life_days"] = np.nan
    prod["shelf_life_source"] = ""
    prod["is_fresh"] = 1
    prod["rule_note"] = ""

    # ① 데이터 내 유통기한 열
    if sch.get("shelf"):
        s = d.groupby("_key")[sch["shelf"]].first()
        s = pd.to_numeric(prod["_key"].map(s), errors="coerce")
        hit = s.notna() & (s > 0)
        prod.loc[hit, "shelf_life_days"] = s[hit]
        prod.loc[hit, "shelf_life_source"] = "data_column"
    # ② 매핑 파일
    if cfg.shelf_life_map:
        mp = load_table(cfg.shelf_life_map)
        kc = _find(mp.columns, [_norm(sch["product"])] + SYN["product"])
        vc = _find(mp.columns, SYN["shelf"])
        mp = mp.dropna(subset=[kc, vc])
        mser = pd.Series(pd.to_numeric(mp[vc], errors="coerce").values,
                         index=mp[kc].astype(str).str.strip())
        mser = mser[~mser.index.duplicated()]
        s = prod["_prod"].map(mser)
        hit = prod["shelf_life_days"].isna() & s.notna()
        prod.loc[hit, "shelf_life_days"] = s[hit]
        prod.loc[hit, "shelf_life_source"] = "map_file"
    # ③ 키워드 규칙
    rules = load_rules(cfg.rules_path)
    todo = prod["shelf_life_days"].isna()
    if rules and todo.any():
        uniq = prod.loc[todo, "category_text"].unique()
        lut = {}
        for t in uniq:
            for pr, pat, sl, fr, note in rules:
                if pat.search(t):
                    lut[t] = (sl, fr, f"rule#{pr}", note)
                    break
        res = prod.loc[todo, "category_text"].map(lut)
        hit = res.notna()
        idx = res[hit].index
        prod.loc[idx, "shelf_life_days"] = [v[0] for v in res[hit]]
        prod.loc[idx, "is_fresh"] = [v[1] for v in res[hit]]
        prod.loc[idx, "shelf_life_source"] = [v[2] for v in res[hit]]
        prod.loc[idx, "rule_note"] = [v[3] for v in res[hit]]
    # ④ 기본값
    rest = prod["shelf_life_days"].isna()
    prod.loc[rest, "shelf_life_days"] = cfg.default_shelf_life
    prod.loc[rest, "shelf_life_source"] = "default"
    prod["shelf_life_days"] = prod["shelf_life_days"].astype(float).clip(lower=1)
    # 기준일수 W
    prod["window_days"] = np.minimum(np.floor(prod["shelf_life_days"]), cfg.max_window).astype(int).clip(lower=1)
    return prod


# --------------------------------------------------------------------------- #
# 5. 초기재고량 계산 (W일 블록 평균)
# --------------------------------------------------------------------------- #
def _round(x, how):
    if how == "ceil":
        return math.ceil(x - 1e-9)
    if how == "round":
        return int(round(x))
    if how == "floor":
        return math.floor(x + 1e-9)
    return x


def build_calendar(d: pd.DataFrame, cfg: Config):
    lo, hi = d["_day"].min(), d["_day"].max()
    tot = d.groupby("_day")["_qty"].sum().reindex(range(lo, hi + 1), fill_value=0)
    open_days = tot.index[tot > 0].to_numpy() if cfg.drop_closed_days else tot.index.to_numpy()
    closed = sorted(set(range(lo, hi + 1)) - set(open_days.tolist()))
    return open_days, closed


def daily_matrix(d: pd.DataFrame, open_days: np.ndarray):
    """key별 영업일 판매량 배열(희소 → 밀집, 키 단위)"""
    pos = pd.Series(np.arange(len(open_days)), index=open_days)
    g = d.groupby(["_key", "_day"], sort=True)["_qty"].sum().reset_index()
    g["_pos"] = g["_day"].map(pos)
    g = g.dropna(subset=["_pos"])
    g["_pos"] = g["_pos"].astype(int)
    out = {}
    for key, sub in g.groupby("_key", sort=False):
        arr = np.zeros(len(open_days))
        np.add.at(arr, sub["_pos"].to_numpy(), sub["_qty"].to_numpy())
        out[key] = arr
    return out


def compute_initial_stock(series: dict, prod: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    rows = []
    W_map = dict(zip(prod["_key"], prod["window_days"]))
    for key, arr in series.items():
        W = int(W_map[key])
        nz = np.flatnonzero(arr > 0)
        if len(nz) == 0:
            rows.append(dict(_key=key, history_days=0, n_blocks=0, avg_daily_demand=0.0,
                             block_sum_mean=0.0, block_sum_std=0.0, initial_stock_raw=0.0,
                             initial_stock=0, status="no_sales"))
            continue
        start = nz[0] if cfg.history_start == "first_sale" else 0
        x = arr[start:]
        if cfg.lookback_days:
            x = x[-cfg.lookback_days:]
        n = len(x)
        K = n // W
        if K >= 1:
            blocks = x[n - K * W:].reshape(K, W)       # 최근일 기준 정렬, 오래된 잔여 버림
            bsum = blocks.sum(axis=1)
            bmean = blocks.mean(axis=1)                # 블록별 일평균
            mu_blk, sd_blk = bsum.mean(), (bsum.std(ddof=1) if K > 1 else 0.0)
            avg_daily = bmean.mean()                   # 블록 평균들의 전체 평균
            status = "ok" if K >= 2 else "few_blocks(1)"
        else:                                          # 이력 < W일 → 일평균×W 근사
            avg_daily = x.mean()
            mu_blk, sd_blk = avg_daily * W, 0.0
            status = "short_history(<W)"
        kW = (cfg.safety_k_by_window or {}).get(W, cfg.safety_k)
        raw = max(mu_blk + kW * sd_blk, 0.0)
        rows.append(dict(_key=key, history_days=n, n_blocks=K, avg_daily_demand=avg_daily,
                         block_sum_mean=mu_blk, block_sum_std=sd_blk, initial_stock_raw=raw,
                         initial_stock=_round(raw, cfg.rounding), status=status))
    return pd.DataFrame(rows)


def pick_halved_keys(series: dict, cfg: Config):
    """판매 이력이 있는 제품 중 halve_frac 비율을 무작위로 뽑고, 뽑힌 제품마다 감소율을
    [halve_cut_min, halve_cut_max] 균등분포에서 따로 추첨한다.
    반환: ({제품키: 감소율}, 사용한 시드). 백테스트 학습구간 계산과 최종 계산에서
    같은 제품·같은 감소율이 쓰이도록 한 번만 뽑아 재사용한다."""
    if not cfg.halve_frac or cfg.halve_frac <= 0:
        return {}, cfg.halve_seed
    if not (0 <= cfg.halve_cut_min <= cfg.halve_cut_max <= 1):
        raise ValueError(f"감소율 범위가 올바르지 않습니다: {cfg.halve_cut_min} ~ {cfg.halve_cut_max} (0 ≤ min ≤ max ≤ 1)")
    eligible = [k for k, a in series.items() if a.sum() > 0]
    seed = cfg.halve_seed if cfg.halve_seed is not None else int(np.random.SeedSequence().entropy % 2**32)
    n = min(len(eligible), int(round(len(eligible) * min(cfg.halve_frac, 1.0))))
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(eligible), size=n, replace=False) if n > 0 else []
    cuts = rng.uniform(cfg.halve_cut_min, cfg.halve_cut_max, size=n) if n > 0 else []
    return {eligible[i]: round(float(c), 4) for i, c in zip(idx, cuts)}, seed


def apply_halving(stock: pd.DataFrame, cut_map: dict, cfg: Config) -> pd.DataFrame:
    """선택된 제품의 초기재고를 raw × (1 − 감소율) 로 다시 계산(기존 반올림 규칙 적용)."""
    stock = stock.copy()
    stock["initial_stock_before_cut"] = stock["initial_stock"]
    stock["cut_rate"] = stock["_key"].map(cut_map)            # 대상 아님 → NaN
    stock["is_halved"] = stock["cut_rate"].notna()
    m = stock["is_halved"]
    if m.any():
        stock.loc[m, "initial_stock"] = [_round(r * (1 - c), cfg.rounding)
                                         for r, c in zip(stock.loc[m, "initial_stock_raw"],
                                                         stock.loc[m, "cut_rate"])]
    return stock


# --------------------------------------------------------------------------- #
# 6. 재발주 일정
# --------------------------------------------------------------------------- #
def reorder_schedule(res: pd.DataFrame, plan_start_day: int, horizon: int, date_origin):
    recs = []
    for r in res.itertuples():
        W = int(r.window_days)
        for k in range(1, horizon // W + 1):
            day = plan_start_day + k * W
            if day - plan_start_day >= horizon:
                break
            recs.append((r._1 if hasattr(r, "_1") else r.product_key, k, day))
    sch = pd.DataFrame(recs, columns=["product_key", "reorder_no", "reorder_day"])
    if date_origin is not None:
        sch["reorder_date"] = (date_origin + pd.to_timedelta(sch["reorder_day"], unit="D")).dt.date
    return sch


# --------------------------------------------------------------------------- #
# 7. 백테스트 (주기 W, Order-up-to S, FIFO, 유통기한 폐기, 리드타임 0)
# --------------------------------------------------------------------------- #
def simulate(demand: np.ndarray, S: float, W: int, SL: int):
    batches = [[S, 0]] if S > 0 else []                # [수량, 경과일]
    received, sold, lost, waste, so_days = S, 0.0, 0.0, 0.0, 0
    for t, D in enumerate(demand):
        if t > 0 and t % W == 0:                       # 재발주일: 당일 입고
            on = sum(b[0] for b in batches)
            q = max(S - on, 0)
            if q > 0:
                batches.append([q, 0]); received += q
        rem = D
        for b in batches:                              # FIFO 판매
            if rem <= 0:
                break
            take = min(b[0], rem); b[0] -= take; rem -= take
        sold += D - rem; lost += rem; so_days += rem > 1e-9
        for b in batches:
            b[1] += 1
        waste += sum(b[0] for b in batches if b[1] >= SL)
        batches = [b for b in batches if b[1] < SL and b[0] > 1e-9]
    dem = demand.sum()
    return dict(bt_demand=dem, bt_sold=sold, bt_lost=lost, bt_waste=waste, bt_received=received,
                bt_end_stock=sum(b[0] for b in batches),
                bt_fill_rate=(sold / dem) if dem > 0 else np.nan,
                bt_waste_rate=(waste / received) if received > 0 else np.nan,
                bt_stockout_days=so_days)


# --------------------------------------------------------------------------- #
# 8. 파이프라인
# --------------------------------------------------------------------------- #
def run_pipeline(input_path: str, cfg: Config, output: Optional[str] = None, df: pd.DataFrame = None):
    df = load_table(input_path, cfg.sheet) if df is None else df
    meta = load_table(cfg.meta) if cfg.meta else None
    sch = detect_schema(df, cfg)
    d, rep, date_origin = clean_and_validate(df, sch, cfg)

    open_days, closed = build_calendar(d, cfg)
    rep.append({"check": "open_days", "value": len(open_days), "note": ""})
    rep.append({"check": "closed_days_removed", "value": len(closed),
                "note": str(closed[:20]) + (" ..." if len(closed) > 20 else "")})

    prod = assign_shelf_life(d, sch, cfg, meta)
    series = daily_matrix(d, open_days)

    # 무작위 초기재고 반감 대상 선정 (옵션)
    halved_keys, halve_seed = pick_halved_keys(series, cfg)
    if cfg.halve_frac and cfg.halve_frac > 0:
        cfg.halve_seed = halve_seed            # settings 시트에 시드 기록
        rep.append({"check": "random_halving", "value": len(halved_keys),
                    "note": f"frac={cfg.halve_frac}, cut={cfg.halve_cut_min}~{cfg.halve_cut_max}, seed={halve_seed}"})

    # 백테스트: 마지막 N 영업일 분리
    bt = None
    if cfg.backtest_days and cfg.backtest_days < len(open_days) - MAX_WINDOW:
        B = cfg.backtest_days
        train = {k: v[:-B] for k, v in series.items()}
        test = {k: v[-B:] for k, v in series.items()}
        st_tr = apply_halving(compute_initial_stock(train, prod, cfg), halved_keys, cfg) \
            .merge(prod[["_key", "window_days", "shelf_life_days"]])
        sims = []
        for key, S0, W0, SL0 in zip(st_tr["_key"], st_tr["initial_stock"], st_tr["window_days"],
                                    st_tr["shelf_life_days"]):
            out = simulate(test[key], float(S0), int(W0), int(max(1, math.floor(SL0))))
            out["_key"] = key; out["bt_S"] = S0
            sims.append(out)
        bt = pd.DataFrame(sims)

    stock = apply_halving(compute_initial_stock(series, prod, cfg), halved_keys, cfg)
    res = prod.merge(stock, on="_key", how="left")
    res = res.rename(columns={"_key": "product_key", "_prod": "product_id"})
    res["reorder_cycle_days"] = res["window_days"]
    res["order_policy"] = "order-up-to S: 발주량 = max(S - 유효재고, 0), 리드타임<1일(당일입고)"
    last_day = int(d["_day"].max())
    plan_day = last_day + 1
    if cfg.plan_start:
        plan_day = int(cfg.plan_start) if str(cfg.plan_start).lstrip("-").isdigit() else \
            int((pd.Timestamp(cfg.plan_start) - date_origin).days)
    res["plan_start_day"] = plan_day
    res["next_reorder_day"] = plan_day + res["window_days"]
    if date_origin is not None:
        res["plan_start_date"] = (date_origin + pd.Timedelta(days=plan_day)).date()
        res["next_reorder_date"] = (date_origin + pd.to_timedelta(res["next_reorder_day"], unit="D")).dt.date
    if bt is not None:
        res = res.merge(bt.rename(columns={"_key": "product_key"}), on="product_key", how="left")

    front = ["product_key", "product_id", "category_text", "shelf_life_days", "shelf_life_source", "rule_note",
             "is_fresh", "window_days", "history_days", "n_blocks", "avg_daily_demand", "block_sum_mean",
             "block_sum_std", "initial_stock_raw", "initial_stock_before_cut", "initial_stock", "is_halved", "cut_rate",
             "reorder_cycle_days", "plan_start_day",
             "next_reorder_day"]
    front = [c for c in front if c in res.columns]
    res = res[front + [c for c in res.columns if c not in front]]
    res = res.sort_values(["initial_stock", "product_key"], ascending=[False, True]).reset_index(drop=True)

    sched = []
    for r in res.itertuples():
        W = int(r.window_days)
        for k in range(1, cfg.schedule_horizon // W + 1):
            if k * W >= cfg.schedule_horizon:
                break
            sched.append((r.product_key, W, k, plan_day + k * W))
    sched = pd.DataFrame(sched, columns=["product_key", "cycle_days", "reorder_no", "reorder_day"])
    if date_origin is not None and len(sched):
        sched["reorder_date"] = (date_origin + pd.to_timedelta(sched["reorder_day"], unit="D")).dt.date

    summ = (res.groupby(["window_days", "shelf_life_source"])
               .agg(n_products=("product_key", "size"), total_initial_stock=("initial_stock", "sum"),
                    mean_avg_daily=("avg_daily_demand", "mean")).reset_index())
    report = pd.DataFrame(rep)

    if output:
        out = Path(output)
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.suffix.lower() == ".csv":
            res.to_csv(out, index=False, encoding="utf-8-sig")
            sched.to_csv(out.with_name(out.stem + "_reorder.csv"), index=False, encoding="utf-8-sig")
            report.to_csv(out.with_name(out.stem + "_validation.csv"), index=False, encoding="utf-8-sig")
        else:
            with pd.ExcelWriter(out, engine="openpyxl") as xw:
                res.to_excel(xw, sheet_name="initial_stock", index=False)
                summ.to_excel(xw, sheet_name="summary_by_window", index=False)
                if len(sched) <= 1_000_000:
                    sched.to_excel(xw, sheet_name="reorder_schedule", index=False)
                report.to_excel(xw, sheet_name="validation", index=False)
                if bt is not None:
                    cols = ["product_key", "window_days", "shelf_life_days", "bt_S", "bt_demand", "bt_sold",
                            "bt_lost", "bt_waste", "bt_fill_rate", "bt_waste_rate", "bt_stockout_days"]
                    res[[c for c in cols if c in res.columns]].to_excel(xw, sheet_name="backtest", index=False)
                pd.DataFrame([asdict(cfg)]).T.reset_index().rename(columns={"index": "param", 0: "value"}) \
                    .to_excel(xw, sheet_name="settings", index=False)
    return res, sched, report, summ


def main(argv=None):
    p = argparse.ArgumentParser(description="신선식품 초기재고량·재발주 주기 자동 설정")
    p.add_argument("input", help="판매 데이터 경로 (csv/xlsx/parquet/zip, 'a.zip::내부파일' 가능)")
    p.add_argument("-o", "--output", default="initial_stock_result.xlsx")
    p.add_argument("--sheet")
    p.add_argument("--meta", help="제품 메타(카테고리) 파일")
    p.add_argument("--product-col"); p.add_argument("--date-col"); p.add_argument("--qty-col")
    p.add_argument("--store-col"); p.add_argument("--shelf-life-col")
    p.add_argument("--category-cols", nargs="*")
    p.add_argument("--by-store", action="store_true", help="(매장,제품) 단위 계산")
    p.add_argument("--rules", default=str(DEFAULT_RULES), help="유통기한 키워드 규칙 CSV")
    p.add_argument("--shelf-life-map", help="제품ID→유통기한 매핑 파일")
    p.add_argument("--default-shelf-life", type=int, default=7)
    p.add_argument("--history-start", choices=["first_sale", "global"], default="first_sale")
    p.add_argument("--lookback-days", type=int)
    p.add_argument("--keep-closed-days", action="store_true")
    p.add_argument("--keep-negative", action="store_true")
    p.add_argument("--safety-k", type=float, default=0.0)
    p.add_argument("--safety-k-by-window", help='기준일수별 k, 예: "3:-0.5,4:-0.2,5:0.4,7:1.0"')
    p.add_argument("--rounding", choices=["ceil", "round", "floor", "none"], default="ceil")
    p.add_argument("--plan-start", help="초기재고 투입일 (정수 DAY 또는 YYYY-MM-DD)")
    p.add_argument("--schedule-horizon", type=int, default=28)
    p.add_argument("--backtest-days", type=int, default=0)
    p.add_argument("--halve-frac", type=float, default=0.5,
                   help="무작위로 초기재고를 깎을 제품 비율 (기본 0.5 = 50%%). 0이면 사용 안 함")
    p.add_argument("--halve-cut-min", type=float, default=0.3, help="감소율 하한 (기본 0.3 = 30%% 감소)")
    p.add_argument("--halve-cut-max", type=float, default=0.6, help="감소율 상한 (기본 0.6 = 60%% 감소)")
    p.add_argument("--halve-seed", type=int, help="난수 시드 (재현용). 생략하면 자동 생성 후 리포트에 기록")
    a = p.parse_args(argv)
    cfg = Config(product_col=a.product_col, date_col=a.date_col, qty_col=a.qty_col, store_col=a.store_col,
                 shelf_life_col=a.shelf_life_col, category_cols=a.category_cols, group_by_store=a.by_store,
                 rules_path=a.rules, shelf_life_map=a.shelf_life_map, default_shelf_life=a.default_shelf_life,
                 history_start=a.history_start, lookback_days=a.lookback_days,
                 drop_closed_days=not a.keep_closed_days, clip_negative=not a.keep_negative,
                 safety_k=a.safety_k, rounding=a.rounding,
                 safety_k_by_window=({int(x.split(':')[0]): float(x.split(':')[1]) for x in a.safety_k_by_window.split(',')}
                                     if a.safety_k_by_window else None), plan_start=a.plan_start,
                 schedule_horizon=a.schedule_horizon, backtest_days=a.backtest_days, sheet=a.sheet, meta=a.meta,
                 halve_frac=a.halve_frac, halve_cut_min=a.halve_cut_min, halve_cut_max=a.halve_cut_max,
                 halve_seed=a.halve_seed)
    res, sched, report, summ = run_pipeline(a.input, cfg, a.output)
    print(report.to_string(index=False))
    print("\n[기준일수 W별 요약]\n" + summ.to_string(index=False))
    print(f"\n[상위 10개 제품]\n" + res.head(10)[["product_key", "shelf_life_days", "window_days",
          "avg_daily_demand", "initial_stock", "next_reorder_day"]].to_string(index=False))
    if a.halve_frac > 0:
        h = res[res["is_halved"]]
        print(f"\n[랜덤 반감] 대상 {len(h)}개 제품 (비율 {a.halve_frac}, 감소율 {a.halve_cut_min}~{a.halve_cut_max}, "
              f"seed={cfg.halve_seed})")
        print(h[["product_key", "window_days", "initial_stock_before_cut", "cut_rate", "initial_stock"]]
              .head(10).to_string(index=False))
    if "bt_fill_rate" in res:
        tot = res[["bt_demand", "bt_sold", "bt_waste", "bt_received"]].sum()
        print(f"\n[백테스트 {a.backtest_days}일] 전체 충족률 {tot.bt_sold / tot.bt_demand:.3f}, "
              f"폐기율 {tot.bt_waste / tot.bt_received:.3f}")
    print(f"\n저장: {a.output}")


if __name__ == "__main__":
    main()
