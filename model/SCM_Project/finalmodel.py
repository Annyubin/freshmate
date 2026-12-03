#!/usr/bin/env python3
"""
finalmodel.py — 최종 수요예측 모델 (v2-final) + 팀 공유용 예측 파일 생성

[이 파일의 역할 한 줄]
  LightGBM 모델(요일·공휴일 피처 포함)로 1~7일 후 수요를 예측하고,
  편향 보정·불확실성(sigma, 분위수)까지 붙여서 팀원들이 바로 쓸 파일로 내보낸다.

[모델의 세 가지 규칙]
  ① 비율 예측: 판매량 대신 '평소(최근 28일 평균) 대비 몇 배'를 학습한 뒤 평소 판매를 곱해 되돌린다
  ② 조기 종료: 트리 수를 학습 기간 끝부분으로 시험해 자동으로 정한다 (최대 400개)
  ③ 학습에 없던 공휴일 꼬리표가 붙은 날짜는 평범한 날로 예측한다

[먼저 실행되어 있어야 하는 것]
  build_panel → external_priors → holiday_anchor → holiday_effects  (evaluate.py 는 같은 폴더에)
  ※ 파일 이름을 바꿨어도 상관없음. 이 파일은 그 결과물(data/cache/, reports/)만 읽는다.

[하는 일]
 1) 최종 모델 학습·예측: h = 1~7일 후 각각, evaluate.py 와 같은 5개 fold (학습은 fold 시작 전 데이터만)
 2) 여름 공휴일 추가 검증 (학습 구간 안에서): 부활절·메모리얼데이·독립기념일·노동절(표시 연도 2017년)을
    '그 직전까지의 데이터'로 예측해 본다 → 평가 구간(10~2월)에 없는 공휴일도 학습이 되는지 확인
 3) 편향 보정: '예측 시점 이전에 이미 채점이 끝난 예측들'의 실제합/예측합 비율을 곱한다 (누수 없음)
      - 방식 A(기본): 비율 하나 (핵심/기타 상품 따로)
      - 방식 B(비교용): 공휴일 구간은 공휴일 구간끼리의 비율을 따로
 4) 불확실성: 같은 '이미 채점된 예측'의 오차로
      - 예측값 크기별(20구간) 오차 분포 → sigma, 50·90·95% 분위수
      - 공휴일 구간은 오차가 크므로 '공휴일 오차 / 평상시 오차' 배율을 곱함
    정규분포를 가정하지 않으므로 0이 많은 신선식품 데이터에도 맞는다.
 5) 채점: 전체 구간·공휴일 구간·여름 공휴일 검증, 그리고 분위수 적중률(실제가 q90 이하인 비율 ≈ 90%?)
 6) 팀 공유 파일 생성: forecast_share/ 폴더

[산출물]
 forecast_share/forecast.csv     : 예측 결과 (팀원들이 쓰는 파일)
 forecast_share/series_info.csv  : 상품(시계열) 정보
 forecast_share/README.md        : 열 정의·가정·사용법
 reports/final_model_report.md   : 성능·보정·분위수 검증 결과
"""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

import atexit

import numpy as np
import pandas as pd

import evaluate as ev

# ============================== 설정 ==============================
PROJECT_DIR = Path(__file__).resolve().parent
CACHE_DIR = PROJECT_DIR / "data" / "cache"
REPORT_DIR = PROJECT_DIR / "reports"
SHARE_DIR = PROJECT_DIR / "forecast_share"            # 팀 공유 결과 폴더
VERSION = "v2-final"
TARGET_MODE = "ratio"                                   # 규칙 ① 비율 예측 ("abs" = 판매량 그대로)
RULE_LOG_NAME = "auto_rules_log.csv"

# 날짜 표시: 복원한 달력(2005-03-23 시작)과 월·일·요일·공휴일 배치가 같은 2016-03-23 시작으로 표시.
# 4018일 = 11년(574주)이라 요일이 그대로이고, 부활절·추수감사절 날짜도 같다. 실제 연도는 알 수 없음.
DISPLAY_SHIFT_DAYS = 4018

# 자동 규칙: 데이터 길이에 맞춰 스스로 정함
#   ① 조기 종료: 학습 구간의 마지막 10%(최소 7일)를 검증용으로 떼어 내 트리를 늘려 가다가,
#      검증 오차가 50번 연속 안 좋아지면 멈춤 → 그 트리 수로 전체 학습 구간을 다시 학습 (최대 400개)
#   ② 모르는 공휴일은 평범한 날로: 공휴일 꼬리표(hol_key) 값이 학습 구간에 한 번도 없었으면,
#      그 날짜만 꼬리표를 "none"(평일과 같은 값)으로 바꿔 예측 (다른 정보·다른 날짜는 그대로)
AUTO_RULES = True
VAL_SHARE = 0.10
VAL_MIN_DAYS = 7
ES_PATIENCE = 50
RULE_LOG: list[dict] = []                 # 규칙이 정한 값 기록 (실행 끝에 요약 출력)


# 규칙 ① 비율 예측: 상품마다 판매 규모가 크게 달라도 같은 눈금으로 학습하기 위함
#   판매량 ÷ 상품 규모(최근 28일 평균)를 예측한 뒤 다시 곱함.
#   판매량 단위 입력(lag, 이동평균, 표준편차)도 같은 규모로 나누고, 규모의 log 값을 입력에 추가.
SCALE_FLOOR_Q = 0.05               # 규모가 0 에 가까울 때 나눗셈 폭주 방지: 학습 행 규모의 하위 5% 값을 최소값으로
QTY_FEATURES = ["lag_0", "lag_1", "lag_2", "lag_3", "lag_4", "lag_5", "lag_6", "lag_same_dow",
                "rmean_7", "rmean_28", "rstd_7", "rstd_28"]

HORIZONS = range(1, 8)
EDGE_SKIP = 28                     # 데이터 시작 28일(패널 유입 구간) 학습 제외
CALIB_WINDOW = 28                  # fold 0 보정용: 학습 구간 마지막 28일을 미리 예측해 오차를 모음
SUMMER_CHECK = True                # 여름 공휴일 추가 검증 (표시 연도 2017년 부활절·메모리얼데이·독립기념일·노동절)
SUMMER_HOLIDAYS = ["Easter", "MemorialDay", "IndependenceDay", "LaborDay"]
CALIBRATION = "A"                  # 공유 파일에 쓸 보정 방식: "A"(비율 하나) / "B"(공휴일 구간 따로) / "none"
N_BINS = 20                        # 분위수 계산용 예측값 구간 수
MIN_HOL_ROWS = 300                 # 공휴일 오차 배율을 계산할 최소 행 수
LGBM_PARAMS = dict(objective="tweedie", tweedie_variance_power=1.2, n_estimators=400,
                   learning_rate=0.05, num_leaves=31, min_child_samples=100,
                   subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                   random_state=42, verbose=-1)
FEATURES = ["lag_0", "lag_1", "lag_2", "lag_3", "lag_4", "lag_5", "lag_6", "lag_same_dow",
            "rmean_7", "rmean_28", "rstd_7", "rstd_28", "zero_ratio_7", "zero_ratio_28",
            "days_since_sale", "last_price", "rel_price_28", "last_disc_rate",
            "traffic_lag", "traffic_rmean_7", "path_cat", "commodity_cat", "is_core_int",
            "dow_real", "hol_key_cat"]
EVAL_HOLIDAYS = ["Thanksgiving", "Christmas", "NewYear"]
WEEKDAYS_KO = ["월", "화", "수", "목", "금", "토", "일"]
# ==================================================================


def log(msg: str) -> None:
    print(msg, flush=True)


# ----------------------------------------------------------------------------- 준비
def load_context():
    cal = pd.read_csv(REPORT_DIR / "holiday_calendar_trans.csv")
    cal["hol_key"] = np.where(cal["holiday"].notna(),
                              cal["holiday"].astype(str) + "_" + cal["offset"].fillna(0).astype(int).astype(str), "none")
    ph = pd.read_csv(REPORT_DIR / "weekday_phase_trans.csv")
    phase = int(ph.sort_values("M5 상관", ascending=False).iloc[0]["shift"])
    cmap = pd.read_csv(REPORT_DIR / "category_map.csv")
    com2cat = dict(zip(cmap["trans_commodity"], cmap["favorita_family"]))
    panel = pd.read_parquet(CACHE_DIR / "panel.parquet", columns=["series_id", "DAY", "path", "commodity", "shelf_price"])
    cats = {"path": sorted(panel["path"].dropna().unique()),
            "commodity": sorted(panel["commodity"].dropna().unique()),
            "hol_key": sorted(cal["hol_key"].unique())}
    return cal, phase, com2cat, panel, cats


def add_context(df: pd.DataFrame, cal: pd.DataFrame, phase: int) -> pd.DataFrame:
    df = df.merge(cal[["DAY", "date", "holiday", "offset", "hol_key"]], on="DAY", how="left")
    df["dow_real"] = pd.Categorical((df["DAY"] - 1 + phase) % 7, categories=range(7))
    df["active"] = df["days_since_sale"].notna() & (df["days_since_sale"] <= ev.ACTIVE_WINDOW)
    return df


def prep_X(df: pd.DataFrame, cats: dict) -> pd.DataFrame:
    X = df.copy()
    X["path_cat"] = pd.Categorical(X["path"], categories=cats["path"])
    X["commodity_cat"] = pd.Categorical(X["commodity"], categories=cats["commodity"])
    X["is_core_int"] = X["is_core"].astype(int)
    X["hol_key_cat"] = pd.Categorical(X["hol_key"], categories=cats["hol_key"])
    return X[FEATURES]


def fit_predict(lgb, feats: pd.DataFrame, cutoff: int, test: pd.DataFrame, cats: dict, use_hol: bool = True) -> np.ndarray:
    """cutoff 이전(대상일 기준) 데이터로 학습 → test 예측."""
    tr = feats[(feats["DAY"] < cutoff) & (feats["DAY"] > EDGE_SKIP) & feats["active"]]
    Xtr, Xte = prep_X(tr, cats), prep_X(test, cats)
    n_masked = 0
    if not use_hol:
        Xtr, Xte = Xtr.drop(columns="hol_key_cat"), Xte.drop(columns="hol_key_cat")
    elif AUTO_RULES:                                                     # ② 학습에 없던 공휴일 꼬리표 → 그 날짜만 평범한 날로
        unseen = (~test["hol_key"].isin(set(tr["hol_key"])) & test["hol_key"].ne("none")).to_numpy()
        n_masked = int(unseen.sum())
        if n_masked:
            Xte.loc[unseen, "hol_key_cat"] = "none"

    if TARGET_MODE == "ratio":
        pos = tr["rmean_28"][tr["rmean_28"] > 0]
        floor = float(pos.quantile(SCALE_FLOOR_Q)) if len(pos) else 1.0
        s_tr = np.maximum(tr["rmean_28"].fillna(0).to_numpy(), floor)      # 예측 시점까지의 정보만 (rmean_28 = 이미 있는 피처)
        s_te = np.maximum(test["rmean_28"].fillna(0).to_numpy(), floor)
        Xtr, Xte = scale_X(Xtr, s_tr), scale_X(Xte, s_te)
        w = s_tr                                                         # 가중치 = 규모 (많이 팔리는 상품을 더 중요하게)
    else:
        s_tr, s_te, w = np.ones(len(tr)), np.ones(len(test)), np.ones(len(tr))
    y = tr["target"].to_numpy() / s_tr

    params = dict(LGBM_PARAMS)
    if AUTO_RULES:                                                       # ① 조기 종료로 트리 수 정하기
        days = np.sort(tr["DAY"].unique())
        n_val = max(VAL_MIN_DAYS, int(round(len(days) * VAL_SHARE)))
        is_val = (tr["DAY"] >= days[-n_val]).to_numpy()
        m0 = lgb.LGBMRegressor(**params)
        m0.fit(Xtr[~is_val], y[~is_val], sample_weight=w[~is_val],
               eval_set=[(Xtr[is_val], y[is_val])], eval_sample_weight=[w[is_val]],
               callbacks=[lgb.early_stopping(ES_PATIENCE, verbose=False)])
        params["n_estimators"] = max(int(m0.best_iteration_ or params["n_estimators"]), 1)
        RULE_LOG.append({"cutoff": cutoff, "검증일수": n_val, "트리수": params["n_estimators"], "모르는공휴일_평범한날처리행": n_masked})
    m = lgb.LGBMRegressor(**params)
    m.fit(Xtr, y, sample_weight=w)
    return np.clip(m.predict(Xte) * s_te, 0, None)


def summarize_rules() -> None:
    """자동 규칙이 정한 값 요약 (실행 끝에 자동 출력)."""
    if not RULE_LOG:
        return
    r = pd.DataFrame(RULE_LOG)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    r.to_csv(REPORT_DIR / RULE_LOG_NAME, index=False, encoding="utf-8-sig")
    print(f"\n[자동 규칙 요약] 학습 {len(r)}번: 트리 수 평균 {r['트리수'].mean():.0f} (최소 {r['트리수'].min()}, 최대 {r['트리수'].max()}), "
          f"모르는 공휴일 날짜를 평범한 날로 처리한 예측 {int((r['모르는공휴일_평범한날처리행'] > 0).sum())}번 → reports/{RULE_LOG_NAME}", flush=True)


atexit.register(summarize_rules)


def scale_X(X: pd.DataFrame, s: np.ndarray) -> pd.DataFrame:
    """판매량 단위 입력을 상품 규모로 나누고, 규모의 크기 정보(log)를 따로 넣음."""
    X = X.copy()
    for c in QTY_FEATURES:
        if c in X:
            X[c] = X[c].to_numpy() / s
    X["log_scale"] = np.log(s)
    return X


# ----------------------------------------------------------------------------- 보정·불확실성
def calib_ratios(pool: pd.DataFrame) -> dict:
    """이미 채점된 예측들(pool)로 실제합/예측합 비율. 핵심/기타 따로, 공휴일 구간 따로(방식 B)."""
    r = {}
    for core in (True, False):
        g = pool[pool["is_core"] == core]
        base = g[~g["is_hol"]] if (~g["is_hol"]).any() else g
        r[("A", core)] = g["target"].sum() / max(g["pred_raw"].sum(), 1e-9)
        r[("B", core, False)] = base["target"].sum() / max(base["pred_raw"].sum(), 1e-9)
        h = g[g["is_hol"]]
        r[("B", core, True)] = (h["target"].sum() / max(h["pred_raw"].sum(), 1e-9)
                               if len(h) >= MIN_HOL_ROWS else r[("A", core)])
    return r


def apply_calib(df: pd.DataFrame, r: dict, method: str) -> np.ndarray:
    if method == "none":
        return df["pred_raw"].to_numpy()
    if method == "A":
        f = np.where(df["is_core"], r[("A", True)], r[("A", False)])
    else:
        f = np.array([r[("B", c, h)] for c, h in zip(df["is_core"], df["is_hol"])])
    return df["pred_raw"].to_numpy() * f


def uncertainty_model(pool: pd.DataFrame, pred_col: str) -> dict:
    """예측값 크기별 구간의 오차 분포 + 공휴일 오차 배율."""
    p = pool[pred_col].to_numpy()
    e = pool["target"].to_numpy() - p
    edges = np.unique(np.quantile(p, np.linspace(0, 1, N_BINS + 1)))
    b = np.clip(np.digitize(p, edges[1:-1]), 0, len(edges) - 2)
    tab = {}
    for i in range(len(edges) - 1):
        ei = e[b == i]
        if len(ei) < 30:
            ei = e
        tab[i] = (float(np.std(ei)), *np.quantile(ei, [0.5, 0.9, 0.95]))
    hol = pool["is_hol"].to_numpy()
    if hol.sum() >= MIN_HOL_ROWS and (~hol).sum() > 0:
        factor = float(np.sqrt(np.mean(e[hol] ** 2)) / max(np.sqrt(np.mean(e[~hol] ** 2)), 1e-9))
    else:
        factor = 1.0
    return {"edges": edges, "tab": tab, "hol_factor": max(factor, 1.0)}


def apply_uncertainty(pred: np.ndarray, is_hol: np.ndarray, um: dict) -> pd.DataFrame:
    edges = um["edges"]
    b = np.clip(np.digitize(pred, edges[1:-1]), 0, len(edges) - 2)
    t = np.array([um["tab"][i] for i in b])          # sigma, e50, e90, e95
    k = np.where(is_hol, um["hol_factor"], 1.0)
    return pd.DataFrame({"sigma": t[:, 0] * k,
                         "q50": np.clip(pred + t[:, 1] * k, 0, None),
                         "q90": np.clip(pred + t[:, 2] * k, 0, None),
                         "q95": np.clip(pred + t[:, 3] * k, 0, None)})


# ----------------------------------------------------------------------------- 채점 보조
def pooled(df: pd.DataFrame, pred_col: str, label: str) -> list[dict]:
    rows = []
    for gname, s in {"전체": df, "핵심": df[df["is_core"]], "기타": df[~df["is_core"]]}.items():
        if s.empty:
            continue
        err = s[pred_col] - s["target"]
        tot = s["target"].sum()
        rows.append({"구분": label, "group": gname, "rows": len(s), "RMSE": float(np.sqrt((err ** 2).mean())),
                     "WAPE": 100 * err.abs().sum() / tot if tot > 0 else np.nan,
                     "Bias": 100 * err.sum() / tot if tot > 0 else np.nan})
    return rows


# ----------------------------------------------------------------------------- main
def main() -> None:
    import lightgbm as lgb

    t0 = time.time()
    cal, phase, com2cat, panel, cats = load_context()
    day1 = pd.to_datetime(cal.loc[cal["DAY"] == 1, "date"].iloc[0]).date() + dt.timedelta(days=DISPLAY_SHIFT_DAYS)
    summer = cal[(cal["holiday"].isin(SUMMER_HOLIDAYS)) & (cal["offset"] == -3) & (cal["DAY"] > 365)
                 & (cal["DAY"] < ev.FOLDS[0][0])][["DAY", "holiday"]].values.tolist()
    log(f"달력: DAY 1 = {day1:%Y-%m-%d} ({WEEKDAYS_KO[phase]}요일), 보정 방식 = {CALIBRATION}")
    if SUMMER_CHECK:
        log("여름 공휴일 추가 검증: " + ", ".join(f"{h}(DAY {d + 3})" for d, h in summer))

    out_rows, scores, summer_rows, cal_log = [], [], [], []
    for h in HORIZONS:
        feats = pd.read_parquet(CACHE_DIR / f"features_h{h}.parquet")
        feats = add_context(feats[feats["target"].notna()], cal, phase)
        feats["is_hol"] = feats["holiday"].notna()
        pool_parts = []

        # (a) fold 0 보정용: 학습 구간 마지막 28일을 그 직전 데이터로 예측
        c0 = ev.FOLDS[0][0] - CALIB_WINDOW
        cw = feats[feats["DAY"].between(c0, ev.FOLDS[0][0] - 1) & feats["active"]].copy()
        cw["pred_raw"] = fit_predict(lgb, feats, c0, cw, cats)
        pool_parts.append(cw)

        # (b) 여름 공휴일 추가 검증: 공휴일 T-3 직전까지로 학습 → T-3~T+1 예측 (최종 모델 vs 공휴일 정보 없음)
        if SUMMER_CHECK:
            for start, name in summer:
                sw = feats[feats["DAY"].between(start, start + 4) & feats["active"]].copy()
                sw["pred_raw"] = fit_predict(lgb, feats, start, sw, cats)
                sw["pred_nohol"] = fit_predict(lgb, feats, start, sw, cats, use_hol=False)
                sw["summer_holiday"] = name
                pool_parts.append(sw.drop(columns=["pred_nohol", "summer_holiday"]))
                summer_rows.append(sw)

        # (c) 평가 fold: 예측 → 보정·불확실성은 '그 fold 이전에 채점된 예측'으로만 계산
        for k, (start, end) in enumerate(ev.FOLDS):
            te = feats[feats["DAY"].between(start, end)].copy()
            te["pred_raw"] = fit_predict(lgb, feats, start, te, cats)
            pool = pd.concat(pool_parts, ignore_index=True)
            r = calib_ratios(pool)
            for mth in ("A", "B", "none"):
                te[f"pred_{mth}"] = apply_calib(te, r, mth)
            pool["pred_cal"] = apply_calib(pool, r, CALIBRATION)
            um = uncertainty_model(pool, "pred_cal")
            unc = apply_uncertainty(te[f"pred_{CALIBRATION}"].to_numpy(), te["is_hol"].to_numpy(), um)
            te[["sigma", "q50", "q90", "q95"]] = unc.values
            te["fold"] = k
            cal_log.append({"h": h, "fold": k, "보정A_핵심": r[("A", True)], "보정A_기타": r[("A", False)],
                            "보정B_핵심_공휴일": r[("B", True, True)], "공휴일오차배율": um["hol_factor"],
                            "보정에_쓴_행수": len(pool)})
            out_rows.append(te)
            pool_parts.append(te[te["active"]][pool_parts[0].columns.intersection(te.columns)])
        log(f"h={h} 완료 (누적 {time.time() - t0:,.0f}초)")

    res = pd.concat(out_rows, ignore_index=True)

    # ---------------- 채점 (active 행 = evaluate.py 와 같은 채점 대상)
    act = res[res["active"]].copy()
    act["h"] = act["h"].astype(int)
    lines = []
    for mth, label in [("none", "보정 없음"), ("A", "보정A(비율 하나)"), ("B", "보정B(공휴일 따로)")]:
        sc = ev.score(act[["series_id", "DAY", "h", "fold", "is_core", "target"]].assign(pred=act[f"pred_{mth}"]), label)
        scores.append(sc)
        for hh in (1, 3, 7):
            s = act[act["h"] == hh]
            lines += [dict(r, h=hh) for r in pooled(s[s["holiday"].isin(EVAL_HOLIDAYS)], f"pred_{mth}", label + " · 공휴일 구간")]
    sc_all = pd.concat(scores, ignore_index=True)
    tab_all = ev.summarize(sc_all, "핵심", h_list=(1, 3, 7))[["model", "h", "RMSE", "WAPE", "Bias"]].sort_values(["h", "RMSE"])
    tab_hol = pd.DataFrame(lines)
    tab_hol = tab_hol[tab_hol["group"] == "핵심"][["구분", "h", "rows", "RMSE", "WAPE", "Bias"]].round(3)

    cover = []
    for name, s in {"전체": act, "공휴일 구간": act[act["holiday"].isin(EVAL_HOLIDAYS)]}.items():
        cover.append({"구간": name, "실제 ≤ q50": f"{100 * (s['target'] <= s['q50']).mean():.1f}%",
                      "실제 ≤ q90": f"{100 * (s['target'] <= s['q90']).mean():.1f}%",
                      "실제 ≤ q95": f"{100 * (s['target'] <= s['q95']).mean():.1f}%"})
    cover = pd.DataFrame(cover)

    sm_tab = pd.DataFrame()
    if summer_rows:
        sm = pd.concat(summer_rows, ignore_index=True)
        rows = []
        for name, g in sm.groupby("summer_holiday", sort=False):
            g = g[g["is_core"]]
            for col, lab in [("pred_nohol", "공휴일 정보 없음"), ("pred_raw", "최종 모델")]:
                err = g[col] - g["target"]
                rows.append({"공휴일": name, "모델": lab, "RMSE": float(np.sqrt((err ** 2).mean())),
                             "Bias%": 100 * err.sum() / g["target"].sum()})
        sm_tab = pd.DataFrame(rows).round(3)

    # ---------------- 공유 파일
    SHARE_DIR.mkdir(parents=True, exist_ok=True)
    fc = res.copy()
    fc["forecast"] = fc[f"pred_{CALIBRATION}"]
    fc["target_day"] = fc["DAY"]
    fc["origin_day"] = fc["DAY"] - fc["h"]
    fc["target_date"] = fc["target_day"].map(lambda d: day1 + dt.timedelta(days=int(d) - 1))
    fc["origin_date"] = fc["origin_day"].map(lambda d: day1 + dt.timedelta(days=int(d) - 1))
    fc["weekday"] = fc["target_date"].map(lambda d: WEEKDAYS_KO[d.weekday()])
    fc["holiday_window"] = np.where(fc["holiday"].notna(),
                                    fc["holiday"].astype(str) + " T" + fc["offset"].map(lambda o: f"{int(o):+d}" if pd.notna(o) else ""), "")
    fc = fc.rename(columns={"target": "actual"})
    cols = ["origin_day", "origin_date", "series_id", "h", "target_day", "target_date", "weekday", "holiday_window",
            "forecast", "sigma", "q50", "q90", "q95", "actual", "active", "fold"]
    fc = fc[cols].sort_values(["origin_day", "series_id", "h"])
    for c in ["forecast", "sigma", "q50", "q90", "q95"]:
        fc[c] = fc[c].round(3)
    fc.to_csv(SHARE_DIR / "forecast.csv", index=False, encoding="utf-8-sig")

    meta = pd.read_csv(REPORT_DIR / "series_meta.csv")
    meta["category"] = meta["commodity"].map(com2cat)
    meta["type"] = np.where(meta["is_core"], "핵심 상품", "세부품목 기타(묶음)")
    pr = panel[panel["DAY"] < ev.FOLDS[0][0]].sort_values("DAY").groupby("series_id")["shelf_price"].last()
    meta["last_shelf_price"] = meta["series_id"].map(pr).round(2)
    meta["first_date"] = meta["first_day"].map(lambda d: day1 + dt.timedelta(days=int(d) - 1))
    info = meta[["series_id", "type", "product_id", "n_products", "category", "commodity", "path",
                 "last_shelf_price", "first_day", "first_date", "train_sale_days", "train_qty"]]
    info.to_csv(SHARE_DIR / "series_info.csv", index=False, encoding="utf-8-sig")
    write_readme(fc, day1, phase)

    # ---------------- 리포트
    cl = pd.DataFrame(cal_log).round(3)
    md = [f"# final_model 결과 ({VERSION})", "",
          f"- 모델: LGBM(Tweedie) 요일피처 + 공휴일피처, 학습에서 DAY 1~{EDGE_SKIP} 제외",
          f"- 공유 파일 보정 방식: {CALIBRATION}", "",
          "## 1. 핵심 상품 · 전체 평가 구간 (fold 평균)", "```", tab_all.to_string(index=False), "```", "",
          "## 2. 핵심 상품 · 공휴일 구간 (추수감사절·크리스마스·새해 T-3~T+1)", "```", tab_hol.to_string(index=False), "```", "",
          "## 3. 여름 공휴일 추가 검증 (2017년, 핵심 상품, 1~7일 후 전체)", "```",
          sm_tab.to_string(index=False) if len(sm_tab) else "(실행 안 함)", "```", "",
          "## 4. 분위수 적중률 (실제가 분위수 이하인 비율, 목표 = 50% / 90% / 95%)", "```", cover.to_string(index=False), "```", "",
          "## 5. fold별 보정 비율·공휴일 오차 배율", "```", cl.to_string(index=False), "```"]
    (REPORT_DIR / "final_model_report.md").write_text("\n".join(md), encoding="utf-8")

    log("\n[1] 핵심 상품 · 전체 평가 구간")
    log(tab_all.to_string(index=False))
    log("\n[2] 핵심 상품 · 공휴일 구간")
    log(tab_hol.to_string(index=False))
    if len(sm_tab):
        log("\n[3] 여름 공휴일 추가 검증 (학습 구간 안, 2017년)")
        log(sm_tab.to_string(index=False))
    log("\n[4] 분위수 적중률 (목표 50% / 90% / 95%)")
    log(cover.to_string(index=False))
    log(f"\n완료! ({time.time() - t0:,.0f}초)")
    log(f"  팀 공유: {SHARE_DIR.name}/forecast.csv ({len(fc):,}행), series_info.csv, README.md")
    log("  리포트: reports/final_model_report.md")


def write_readme(fc: pd.DataFrame, day1: dt.date, phase: int) -> None:
    span = f"{fc['target_date'].min()} ~ {fc['target_date'].max()} (DAY {fc['target_day'].min()}~{fc['target_day'].max()})"
    txt = f"""# 신선식품 수요예측 결과 ({VERSION})

## 한 줄 요약
매일(origin_day) 그날까지의 정보로 앞으로 1~7일(h)의 상품별 수요를 예측한 결과입니다.
할인 정책·재고 시뮬레이션의 입력으로 그대로 쓰면 됩니다.

## 가장 중요한 가정
- **forecast 는 '최근 할인 수준이 이어진다고 볼 때의 수요'입니다.**
  모델이 최근 할인율(last_disc_rate)을 입력으로 쓰므로, 예측에 평소 할인 효과가 이미 들어 있습니다.
  할인 모델에서 할인 효과를 곱할 때는 먼저 forecast ÷ (1 + 할인 반응 크기 × 최근 할인율)로
  '할인 없는 수요'로 되돌린 뒤 곱해야 할인 효과를 두 번 세지 않습니다.
- 할인 결정이 이후 예측에 영향을 주지 않는다고 가정합니다 (미리 계산된 고정 예측).
- 매장 전체 합산 기준입니다 (Dunnhumby 패널 가구의 구매량).

## 기간·날짜
- 예측 대상 기간: {span}
- 날짜는 데이터에서 복원한 월·일·요일입니다: DAY 1 = {day1:%Y년 %m월 %d일}({WEEKDAYS_KO[phase]}요일).
  원본 데이터에는 연도가 없어, 요일·공휴일 배치가 같은 2016~2018년으로 표시했습니다 (실제 연도는 알 수 없음).
- 12월 25일은 매장 휴무(거래 0)라 행이 없습니다.
- 평가 기간 전체가 모델이 학습하지 않은 미래 기간입니다 (4주마다 재학습하는 방식으로 예측).

## forecast.csv 열 정의
| 열 | 의미 |
|---|---|
| origin_day / origin_date | 예측을 한 날 (= 발주·할인을 결정하는 날) |
| series_id | 시계열 ID. P_숫자 = 핵심 상품(단품), OTHER = 세부품목별 기타 상품 묶음 |
| h | 며칠 후 예측인지 (1~7) |
| target_day / target_date / weekday | 예측 대상일 |
| holiday_window | 주요 공휴일 앞뒤 구간이면 표시 (예: Thanksgiving T-1 = 추수감사절 전날) |
| forecast | 예측 수요 (개, 편향 보정 적용) |
| sigma | 예측 오차의 표준편차 (공휴일 구간은 더 큼) |
| q50 / q90 / q95 | 수요가 이 값 이하일 확률 50% / 90% / 95% (정규분포 가정 없음) |
| actual | 실제 판매량 → 시뮬레이션에서 '진짜 수요'로 사용 |
| active | 최근 56일 안에 판매가 있었던 시계열 여부 (False = 단종·시즌 종료 가능성) |
| fold | 몇 번째 4주 블록인지 (0~4) |

## 사용 예
- 안전재고 (리드타임 L일, 서비스 수준 95%): h=1~L 의 q95 를 참고하거나, sigma 를 이용해 계산
- 품절 확률: 재고가 q90 이상이면 품절 확률 약 10% 이하
- forecast·분위수는 소수(평균적 기대값)입니다. 실제 발주·재고 수량으로 쓸 때는 올림해서 정수로 쓰세요.
- 같은 target_day 를 여러 origin_day 에서 예측한 행이 있습니다. 시뮬레이션에서는 '그날 결정할 때 쓸 수 있는 예측'(origin_day = 결정일)만 쓰세요.

## 성능
reports/final_model_report.md 참고 (기준선 대비 RMSE, 공휴일 구간 성능, 분위수 적중률).
"""
    (SHARE_DIR / "README.md").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()