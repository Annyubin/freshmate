#!/usr/bin/env python3
"""
4단계: 공통 평가 틀 (모든 모델을 같은 시험지·같은 채점 기준으로 비교)

[VS Code 사용법]
- build_panel.py 를 먼저 실행해 data/cache/ 에 panel.parquet, features_h1~7.parquet 이 있어야 합니다.
- 이 파일을 SCM_Project 폴더 바로 아래에 두고 ▶ 실행하면 베이스라인 점수표가 만들어집니다.

[채점 규칙]
1) Rolling-origin: 평가 구간(DAY 569~708)을 28일씩 5개 블록(fold)으로 나눔.
   fold k 의 모델은 '블록 시작 전날까지'의 데이터로만 학습하고, 블록 안의 날들을 예측.
   (블록 안에서는 매일 새로 들어온 판매 기록으로 피처가 갱신된다고 가정 = 실무의 '매일 예측, 4주마다 재학습')
2) 예측 시점 h = 1~7일 후. h일 후 예측에는 h일 전까지의 정보만 사용 (build_panel.py 에서 보장).
3) 채점 대상: '예측 시점 기준 최근 56일 안에 한 번이라도 팔린 시계열'만 채점.
   → 단종·시즌 종료 상품이 0을 맞혀 점수를 부풀리는 것을 막음. 과거 정보만으로 정하므로 누수 없음.
   데이터 공백일(target 결측)은 자동 제외.
4) 지표: WAPE(%), Bias(%), MASE, RMSE   (R²는 0이 많은 데이터에서 해석이 어려워 제외)
   - MASE 분모 = 해당 fold 학습 구간에서의 '어제 값 그대로 예측' 평균 오차 (M5 방식). 1보다 작으면 그보다 낫다는 뜻.
5) 예측값이 비어 있는 행(이력 부족)은 0으로 채워 모든 모델이 같은 행으로 채점됨.

[다른 모델 채점하는 법 (5·7단계에서 사용)]
    from evaluate import load_eval_rows, score, FOLDS
    rows = load_eval_rows(h)                     # 채점 대상 행 + 피처
    for k, (start, end) in enumerate(FOLDS):
        train = 피처파일[피처파일.DAY < start]    # 학습은 블록 시작 전까지
        test  = rows[rows.fold == k]
        test['pred'] = 모델.predict(...)
    score(예측 DataFrame, model_name='내모델')  → 같은 형식의 점수표

[산출물]
 reports/scores_baseline.csv   : fold × h × 그룹 × 모델별 점수 (long 형식)
 reports/scores_summary.md     : 요약표
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

# ============================== 설정 ==============================
PROJECT_DIR = Path(__file__).resolve().parent
CACHE_DIR = PROJECT_DIR / "data" / "cache"
REPORT_DIR = PROJECT_DIR / "reports"

EVAL_START = 569          # build_panel.py 의 SELECTION_END_DAY + 1 과 같아야 함
BLOCK_DAYS = 28
N_FOLDS = 5
ACTIVE_WINDOW = 56        # 예측 시점 기준 최근 N일 안에 판매가 있어야 채점 대상
HORIZONS = range(1, 8)
# ==================================================================

FOLDS = [(EVAL_START + k * BLOCK_DAYS, EVAL_START + (k + 1) * BLOCK_DAYS - 1) for k in range(N_FOLDS)]
GROUPS = {"핵심": True, "기타": False}


def log(msg: str) -> None:
    print(msg, flush=True)


# ----------------------------------------------------------------------------- 채점 대상 행
def load_eval_rows(h: int) -> pd.DataFrame:
    """h일 후 예측의 채점 대상 행 (fold 번호 포함) + 피처 전체."""
    f = pd.read_parquet(CACHE_DIR / f"features_h{h}.parquet")
    f = f[f["target"].notna()]
    f["fold"] = -1
    for k, (s, e) in enumerate(FOLDS):
        f.loc[f["DAY"].between(s, e), "fold"] = k
    f = f[f["fold"] >= 0]
    # days_since_sale 는 예측 시점(DAY-h) 기준 '마지막 판매 후 경과일' → 예측 시점 기준 최근 N일 안의 판매 여부
    active = f["days_since_sale"].notna() & (f["days_since_sale"] <= ACTIVE_WINDOW)
    return f[active].copy()


# ----------------------------------------------------------------------------- 베이스라인
def baseline_predictions(rows: pd.DataFrame) -> dict[str, pd.Series]:
    """모두 예측 시점(DAY-h)까지의 정보만 사용 (피처 파일의 열을 그대로 씀)."""
    lags3 = rows[["lag_0", "lag_1", "lag_2"]]
    return {
        "항상 0": pd.Series(0.0, index=rows.index),
        "어제 값(naive)": rows["lag_0"],
        "지난주 같은 요일": rows["lag_same_dow"],
        "3일 이동평균": lags3.mean(axis=1, skipna=True),
        "7일 이동평균": rows["rmean_7"],
        "28일 이동평균": rows["rmean_28"],
    }


# ----------------------------------------------------------------------------- MASE 분모
_SCALE_CACHE: dict[int, pd.Series] = {}


def mase_scale(cutoff_day: int) -> pd.Series:
    """시계열별 학습 구간(cutoff 이전)에서 '어제 값' 예측의 평균 절대오차."""
    if cutoff_day not in _SCALE_CACHE:
        p = pd.read_parquet(CACHE_DIR / "panel.parquet", columns=["series_id", "DAY", "qty"])
        p = p[p["DAY"] < cutoff_day].sort_values(["series_id", "DAY"])
        p["absdiff"] = p.groupby("series_id")["qty"].diff().abs()
        _SCALE_CACHE[cutoff_day] = p.groupby("series_id")["absdiff"].mean()
    return _SCALE_CACHE[cutoff_day]


# ----------------------------------------------------------------------------- 채점
def score(pred: pd.DataFrame, model_name: str) -> pd.DataFrame:
    """
    pred: 열 series_id, DAY, h, fold, is_core, target, pred
    반환: fold × h × 그룹(핵심/기타/전체) 별 WAPE, Bias, MASE, RMSE, 행 수
    """
    pred = pred.copy()
    n_missing = int(pred["pred"].isna().sum())
    pred["pred"] = pred["pred"].fillna(0.0).clip(lower=0)
    out = []
    for (k, h), g in pred.groupby(["fold", "h"]):
        scale = mase_scale(FOLDS[k][0])
        subsets = {"전체": g, **{name: g[g["is_core"] == flag] for name, flag in GROUPS.items()}}
        for gname, s in subsets.items():
            if s.empty:
                continue
            err = s["pred"] - s["target"]
            tot = s["target"].sum()
            mae_series = err.abs().groupby(s["series_id"]).mean()
            sc = scale.reindex(mae_series.index)
            ok = sc > 0
            out.append({
                "model": model_name, "fold": k, "h": h, "group": gname, "rows": len(s),
                "series": s["series_id"].nunique(),
                "WAPE": 100 * err.abs().sum() / tot if tot > 0 else np.nan,
                "Bias": 100 * err.sum() / tot if tot > 0 else np.nan,
                "MASE": (mae_series[ok] / sc[ok]).mean() if ok.any() else np.nan,
                "RMSE": float(np.sqrt((err ** 2).mean())),
            })
    res = pd.DataFrame(out)
    res.attrs["n_missing_pred"] = n_missing
    return res


def summarize(scores: pd.DataFrame, group: str = "핵심", h_list=(1, 3, 7)) -> pd.DataFrame:
    """fold 평균 ± 표준편차 요약표 (지정한 그룹, 지정한 h)."""
    s = scores[(scores["group"] == group) & (scores["h"].isin(h_list))]
    agg = s.groupby(["model", "h"]).agg(
        WAPE=("WAPE", "mean"), WAPE_sd=("WAPE", "std"),
        Bias=("Bias", "mean"), MASE=("MASE", "mean"), RMSE=("RMSE", "mean")).round(3)
    return agg.reset_index()


# ----------------------------------------------------------------------------- main
def main() -> None:
    log("[평가 설계]")
    for k, (s, e) in enumerate(FOLDS):
        log(f"  fold {k}: 학습 DAY < {s} / 평가 DAY {s}~{e}")
    log(f"  채점 대상: 예측 시점 기준 최근 {ACTIVE_WINDOW}일 안에 판매가 있었던 시계열\n")

    all_scores = []
    for h in HORIZONS:
        rows = load_eval_rows(h)
        base = rows[["series_id", "DAY", "h", "fold", "is_core", "target"]]
        for name, p in baseline_predictions(rows).items():
            sc = score(base.assign(pred=p.values), name)
            all_scores.append(sc)
        log(f"h={h}: 채점 행 {len(rows):,} (핵심 {int(rows['is_core'].sum()):,} / 기타 {int((~rows['is_core']).sum()):,}), "
            f"시계열 {rows['series_id'].nunique():,}개")

    scores = pd.concat(all_scores, ignore_index=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    scores.to_csv(REPORT_DIR / "scores_baseline.csv", index=False, encoding="utf-8-sig")

    md = ["# 베이스라인 점수표", "",
          f"- fold {N_FOLDS}개 × {BLOCK_DAYS}일, 평가 DAY {FOLDS[0][0]}~{FOLDS[-1][1]}",
          f"- 채점 대상: 예측 시점 기준 최근 {ACTIVE_WINDOW}일 내 판매가 있었던 시계열", ""]
    for group in ["핵심", "기타", "전체"]:
        tab = summarize(scores, group)
        md += [f"## {group} 시계열 (fold 평균, WAPE_sd = fold 간 표준편차)", "", "```", tab.to_string(index=False), "```", ""]
        log(f"\n[{group}] h = 1, 3, 7")
        log(tab.to_string(index=False))
    (REPORT_DIR / "scores_summary.md").write_text("\n".join(md), encoding="utf-8")
    log("\n완료! reports/scores_baseline.csv, reports/scores_summary.md")


if __name__ == "__main__":
    main()