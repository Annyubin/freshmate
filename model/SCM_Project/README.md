# 신선식품 수요예측 모델 (SCM_Project)

> **먼저 읽어 주세요.** 이 폴더의 `finalmodel.py`는 파이프라인의 **마지막 단계**입니다.
> 데이터 정제와 외부 데이터(M5·Favorita) 활용은 앞 단계 코드에서 이미 끝났고, 그 결과가 `data/cache/`와 `reports/`에 저장되어 있어 `finalmodel.py`는 그 결과만 읽습니다.
> 그래서 `finalmodel.py`만 보면 trans-prod 하나만 쓴 것처럼 보이지만, **실제로는 3개 데이터셋을 사용했습니다.**

---

## 1. 데이터셋 3개와 각각의 역할

| 데이터셋 | 출처 | 역할 | 모델에 들어간 방식 |
|---|---|---|---|
| **trans-prod** | Dunnhumby The Complete Journey (일부) | **예측 대상**. 상품별 일 판매량 | 판매량·가격·할인·방문객 피처 23개의 원천 |
| **M5** | Kaggle M5 Forecasting (Walmart, 미국) | trans-prod에 없던 **요일과 실제 날짜 복원** | "실제 요일", "공휴일 위치" 피처 2개의 근거 |
| **Favorita** | Kaggle Corporación Favorita (에콰도르) | 요일 복원 결과의 **교차 검증**, 공휴일 효과 비교 실험 | 요일 위상 확인 (공휴일 배수는 실험 결과 미사용) |

**왜 외부 데이터가 필요했나:** trans-prod에는 날짜가 없고 `DAY 1, 2, 3…` 번호만 있습니다. 그래서 무슨 요일인지, 언제가 공휴일인지 알 수 없었습니다.

- **요일 복원:** M5(미국 소매)의 요일 판매 패턴과 비교해 **DAY 1 = 수요일**로 확정 (상관 0.969). Favorita로 따로 맞춰도 같은 답 (0.946)
- **날짜 복원:** M5에서 측정한 미국 공휴일 판매 패턴과 비교해 **DAY 1 = 3월 23일**로 확정 (상관 0.927). 거래가 0인 두 날(DAY 278, 643)이 정확히 365일 간격의 크리스마스, 판매 급증 1·2위 날이 두 해의 추수감사절 전날로 맞아떨어짐
- 이 달력 덕분에 공휴일 피처를 만들 수 있었고, 공휴일 앞뒤 구간의 예측 오차(RMSE)가 14~23% 줄었습니다.

원본 데이터는 용량과 이용 약관 때문에 올리지 않았습니다. 다시 처음부터 돌리려면 위 출처에서 받아 `data/` 폴더에 두면 됩니다 (5번 참고).

---

## 2. 전체 파이프라인 (실행 순서)

**FreshMate 통합 상태:** 현재 이 폴더에는 `claude_eda.py`, `claudebuild.py`, `evaluate.py`, `hoilday1.py`, `hoildayeffect2.py`, `finalmodel.py`가 들어 있습니다. 아래 표의 3번 요일 위상 추정 코드(`cm5f`)와 원본 trans-prod·M5·Favorita 파일은 포함되지 않아, 해당 단계는 저장된 `reports/` 결과를 사용합니다. `data/cache/trans_prod_raw.parquet`에서 `claudebuild.py`의 패널·특징 재생성은 가능합니다. FreshMate 화면의 "친구 전처리부터 재생성" 버튼은 이 코드와 사용 가능한 공휴일 단계를 연결합니다.

| 순서 | 파일 (원래 이름 → 현재 이름) | 사용 데이터 | 하는 일 | 결과물 |
|---|---|---|---|---|
| 1 | `claude_eda.py` (보조 코드) | Favorita items | 품목별 신선 여부 탐색. 전체 3개 데이터셋 점검 코드는 미포함 | `reports/data_report.md`는 기존 결과 |
| 2 | `build_panel.py` → `claudebuild` (확인 필요) | trans-prod | **전처리 전체** (아래 3번) | `data/cache/panel.parquet`, `features_h1~7.parquet`, `reports/fresh_scope.csv`, `reports/series_meta.csv` |
| 3 | `external_priors.py` → `cm5f` (확인 필요) | **M5, Favorita**, trans-prod | 요일 패턴 추출, **요일 위상 추정** | `reports/weekday_phase_trans.csv`, `weekday_index_external.csv`, `category_map.csv` |
| 4 | `evaluate.py` (이름 변경 금지) | trans-prod | 공통 평가 틀 (분할, 베이스라인, 지표) | `reports/scores_baseline.csv` |
| 5 | `holiday_anchor.py` → `hoilday1` | **M5**, trans-prod | 공휴일 패턴으로 **실제 날짜 복원** | `reports/anchor_candidates.csv`, `anchor_holiday_check.csv`, `trans_anomalies.csv` |
| 6 | `holiday_effects.py` → `hoildayeffect2` | **M5, Favorita**, trans-prod | trans-prod 공휴일 달력 생성, 공휴일 효과 측정 | `reports/holiday_calendar_trans.csv`, `holiday_mult_*.csv` |
| 7 | `finalmodel.py` | 위 결과물 | **최종 모델** 학습·예측·보정·예측 구간 | `forecast_share/`, `reports/final_model_report.md` |

실험 기록용 (최종 모델에 미채택, 근거 자료):
- `model_shrinkage.py` → `modelshrink`: 외부 데이터 요일 배수를 오프셋으로 넣는 실험 → 효과 없음
- `model_holiday.py` → `hoildaymodel3`: 공휴일 반영 방식 6가지 비교 → 공휴일 피처 방식 채택, Favorita 배수는 오히려 악화

---

## 3. 전처리 요약 (build_panel)

1. **신선 범위 필터:** 품목(COMMODITY) 22개만 사용 → 517,955행 중 451,880행 (87.2%). 통조림 채소·과일 등 상온 품목 제외
2. **매장 합산:** 상품 × 일 단위로 전체 매장 판매를 합침 (패널 가구 데이터라 매장별로는 너무 희소)
3. **정가 계산:** 정가 = (SALES_VALUE − RETAIL_DISC) ÷ QUANTITY
4. **판매 없는 날 0 채우기:** 각 상품의 첫 판매일부터. 전체 거래가 0인 DAY 643(크리스마스 휴무)은 결측 처리
5. **핵심 상품 / 기타 구분:** 학습 구간에 568일 중 80일 이상 팔린 상품 622개는 상품별로 예측, 나머지 4,805개는 세부품목별 "기타" 207개로 묶음 (핵심 상품이 판매량의 약 88%)
6. **피처 생성:** 1~7일 후 예측용 피처를 시점별로 생성 (h일 후 예측은 h일 전까지의 정보만 사용)
7. **누수 테스트:** 미래 데이터를 무작위로 바꿔도 과거 피처가 변하지 않는지 자동 검사 (7개 시점 모두 통과)

---

## 4. 폴더 구조

```
SCM_Project/
├─ README.md                 ← 이 파일
├─ (2번 표의 코드 파일들)
├─ data/
│   └─ cache/                ← 전처리 결과 (finalmodel.py가 읽음)
├─ reports/                  ← 단계별 결과와 근거 자료 (2번 표의 '결과물' 참고)
└─ forecast_share/           ← 팀원용 예측 결과 (forecast.csv, series_info.csv, README.md)
```

### reports/ 파일 안내

`reports/`에는 파일이 많지만, 용도는 네 가지뿐입니다. **finalmodel.py를 돌리는 데 필요한 건 A의 4개뿐**이고, 나머지는 각 단계의 결과와 근거 자료입니다.

**A. finalmodel.py 실행에 필요 (지우면 안 됨)**

| 파일 | 만든 단계 | 내용 |
|---|---|---|
| `holiday_calendar_trans.csv` | 6 (M5·Favorita 활용) | DAY → 실제 날짜·공휴일 구간 대응표 |
| `weekday_phase_trans.csv` | 3 (M5·Favorita 활용) | DAY 1이 무슨 요일인지 7가지 후보별 상관계수 |
| `category_map.csv` | 3 | trans-prod 품목 ↔ Favorita 카테고리 대응 |
| `series_meta.csv` | 2 (전처리) | 시계열 목록 (핵심 상품/기타, 품목 경로, 학습 구간 판매일 수) |

**B. 외부 데이터(M5·Favorita) 활용의 근거**

| 파일 | 보여 주는 것 |
|---|---|
| `data_report.md` | 3개 데이터셋 구조 점검 결과 (행 수, 기간, 열) |
| `weekday_index_external.csv` | M5·Favorita의 요일별 판매 지수 |
| `weekday_index_trans.csv` | 요일 복원 후 trans-prod의 요일별 판매 지수 |
| `anchor_candidates.csv` | DAY 1 날짜 후보(1995~2020년 수요일)별 M5 공휴일 패턴 일치도 |
| `anchor_holiday_check.csv` | 확정한 날짜 기준 공휴일별 trans-prod vs M5 판매 변화 비교 |
| `trans_anomalies.csv` | trans-prod에서 평소와 가장 달랐던 날 (크리스마스·추수감사절 전날 등) |
| `trans_calendar.csv` | 날짜 복원 단계의 DAY → 날짜 대응표 |
| `holiday_mult_external.csv`, `holiday_mult_internal.csv` | 공휴일 효과 크기 (M5·Favorita / trans-prod) |

**C. 전처리·평가·모델 결과**

| 파일 | 내용 |
|---|---|
| `fresh_scope.csv` | 신선 범위 필터의 품목별 포함/제외 |
| `scores_baseline.csv`, `scores_summary.md` | 베이스라인(이동평균 등) 점수 |
| `final_model_report.md` | **최종 모델 성능** (기준선 대비, 공휴일 구간, 예측 구간 적중률) |
| `accuracy_by_level.md` (있는 경우) | 집계 수준별 정확도와 잡음 하한 |

**D. 실험 기록 (최종 모델에 미채택, 채택하지 않은 이유의 근거)**

| 파일 | 실험 |
|---|---|
| `k_tuning.csv`, `scores_models.csv`, `scores_models_summary.md`, `weekday_index_fold0.csv` | 외부 데이터 요일 배수를 오프셋으로 넣는 실험 → 효과 없음 |
| `scores_holiday_models.csv`, `scores_holiday_windows.csv`, `holiday_case_days.csv`, `scores_holiday_summary.md` | 공휴일 반영 방식 6가지 비교 → 공휴일 피처 방식 채택 |

할인 시뮬레이션 관련 파일(`discount_*`, `sdp_policy_example.csv`)은 수요예측 모델과 별개인 할인 모델의 결과입니다.

---

## 5. 실행 방법

**빠르게 (결과 재현만):** 캐시가 있으므로 `finalmodel.py`만 실행 (약 10~15분)
```bash
pip install pandas numpy lightgbm pyarrow
python finalmodel.py
```

**처음부터 (전처리 포함):** 원본 데이터를 `data/`에 둔 뒤 2번 표의 1 → 7 순서로 실행
- trans-prod: `data/trans-prod.xlsx`
- M5: `data/sales_train_evaluation.csv/` 폴더에 `sales_train_evaluation.csv`, `calendar.csv`
- Favorita: `data/train_lite.csv`, `data/favorita-grocery-sales-forecasting/` 아래 `items.csv`, `holidays_events.csv`, `train.csv`
- 추가 패키지: `openpyxl`

※ 공유 드라이브 안에서 직접 실행하면 `forecast_share/`의 공유 결과가 덮어써집니다. 반드시 내려받은 개인 복사본에서 실행하세요.

---

## 6. 더 자세한 설명

- 모델 인수인계 문서 (데이터·모델 변천·구조·평가·한계): https://claude.ai/code/artifact/f5a44c08-5116-41ee-8964-0e8af8b239d4
- 최종 모델 성능과 그 이유: https://claude.ai/code/artifact/a641a8ee-7d71-4f89-ba91-e6d5491f6238
