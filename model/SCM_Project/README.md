# 신선식품 수요예측 모델 (SCM_Project)

> **먼저 읽어 주세요.** 이 폴더의 `finalmodel.py`는 파이프라인의 **마지막 단계**입니다.
> 데이터 정제와 외부 데이터(M5·Favorita) 활용은 앞 단계 코드에서 이미 끝났고, 그 결과가 `data/cache/`와 `reports/`에 저장되어 있어 `finalmodel.py`는 그 결과만 읽습니다.
> 그래서 `finalmodel.py`만 보면 trans-prod 하나만 쓴 것처럼 보이지만, **실제로는 3개 데이터셋을 사용했습니다.**

---

## 0. 최종 모델 한눈에

LightGBM 하나로 829개 시계열의 1~7일 후 판매를 예측하고, 편향 보정과 예측 구간(q50·q90·q95)까지 붙여 `forecast_share/`로 내보냅니다. 모델에는 세 가지 규칙이 있습니다.

| 규칙 | 내용 | 이유 |
|---|---|---|
| ① 비율 예측 | 판매량 대신 "평소(최근 28일 평균) 대비 몇 배"를 학습한 뒤 평소 판매를 곱해 되돌림 | 판매 규모가 크게 다른 상품을 같은 눈금으로 학습 |
| ② 조기 종료 | 학습 기간의 마지막 10%로 시험해 트리 수를 자동으로 정함 (최대 400개, 평균 248개) | 데이터 길이에 맞게 과적합 방지 |
| ③ 모르는 공휴일은 평범한 날로 | 학습 기간에 한 번도 없던 공휴일 꼬리표가 붙은 날짜만 평일 값으로 예측 | 배운 적 없는 값으로 우연에 기대는 예측 방지 |

**성능 (핵심 상품, 5개 시험 구간 평균, `reports/final_model_report.md`)**

| 예측 시점 | WAPE | RMSE | Bias |
|---|---|---|---|
| 1일 후 | 71.7% | 1.926 | +0.1% |
| 3일 후 | 74.1% | 2.116 | −1.9% |
| 7일 후 | 78.0% | 2.406 | −1.5% |

- 같은 조건의 7일 이동평균(1일 후 WAPE 78.6%)보다 낮은 오차
- 예측 구간 적중률: 실제 ≤ q90 90.6%, 실제 ≤ q95 95.2% (목표 90% / 95%)

**날짜 표시:** 원본 데이터에는 연도가 없습니다. 복원한 달력과 월·일·요일·공휴일 배치가 같은 **2016년 3월 23일(수)을 DAY 1**로 표시합니다 (실제 연도는 알 수 없음). 예측 기간은 2017-10-12 ~ 2018-02-28로 표시됩니다.

**할인 모델과 연결할 때 주의:** `forecast`는 "최근 할인 수준이 이어진다고 볼 때의 수요"입니다. 모델이 최근 할인율을 입력으로 쓰기 때문입니다. 할인 효과를 곱하기 전에 `forecast ÷ (1 + 할인 반응 크기 × 최근 할인율)`로 되돌려야 할인 효과를 두 번 세지 않습니다 (`forecast_share/README.md` 참고).

---

## 1. 데이터셋 3개와 각각의 역할

| 데이터셋 | 출처 | 역할 | 모델에 들어간 방식 |
|---|---|---|---|
| **trans-prod** | Dunnhumby The Complete Journey (일부) | **예측 대상**. 상품별 일 판매량 | 판매량·가격·할인·방문객 피처 23개의 원천 |
| **M5** | Kaggle M5 Forecasting (Walmart, 미국) | trans-prod에 없던 **요일과 실제 날짜 복원** | "실제 요일", "공휴일 위치" 피처 2개의 근거 |
| **Favorita** | Kaggle Corporación Favorita (에콰도르) | 요일 복원 결과의 **교차 검증** | 요일 위상 확인 |

**왜 외부 데이터가 필요했나:** trans-prod에는 날짜가 없고 `DAY 1, 2, 3…` 번호만 있습니다. 그래서 무슨 요일인지, 언제가 공휴일인지 알 수 없었습니다.

- **요일 복원:** M5(미국 소매)의 요일 판매 패턴과 비교해 **DAY 1 = 수요일**로 확정 (상관 0.969). Favorita로 따로 맞춰도 같은 답 (0.946)
- **날짜 복원:** M5에서 측정한 미국 공휴일 판매 패턴과 비교해 **DAY 1 = 3월 23일**로 확정 (상관 0.927). 거래가 0인 두 날(DAY 278, 643)이 정확히 365일 간격의 크리스마스, 판매 급증 1·2위 날이 두 해의 추수감사절 전날로 맞아떨어짐. 같은 달력 배치를 가진 연도끼리는 구분할 수 없어 2016년 기준으로 표시합니다
- 이 달력 덕분에 공휴일 피처를 만들 수 있었고, 공휴일 앞뒤 구간의 예측 오차(RMSE)가 14~23% 줄었습니다.

trans-prod 원본은 `data/cache/trans_prod_raw.parquet`로 변환해 두었습니다 (**팀 내부 공유용, 외부 공개 금지**). M5·Favorita 원본은 용량과 이용 약관 때문에 올리지 않았습니다. 필요하면 위 출처에서 받아 `data/` 폴더에 두면 됩니다 (5번 참고).

---

## 2. 전체 파이프라인 (실행 순서)

이 공유 폴더는 **결과 재현용**입니다. 2번 단계 코드는 들어 있지 않고, 그 결과물이 `reports/`에 들어 있습니다. 필요하면 담당자(김률리)에게 요청하세요.

| 순서 | 파일 | 사용 데이터 | 하는 일 | 최종 모델이 쓰는 결과물 |
|---|---|---|---|---|
| 1 | `claudebuild.py` | trans-prod | **전처리 전체** (아래 3번) | `data/cache/panel.parquet`, `features_h1~7.parquet`, `reports/series_meta.csv` |
| 2 | `cm5f` (폴더에 없음) | **M5, Favorita**, trans-prod | **요일 위상 추정** (DAY 1 = 수요일) | `reports/weekday_phase_trans.csv`, `category_map.csv` |
| 3 | `evaluate.py` (이름 변경 금지) | trans-prod | 공통 평가 틀 (시험 구간, 베이스라인, 지표) | `finalmodel.py`가 불러서 사용 |
| 4 | `hoilday1.py` | **M5**, trans-prod | 공휴일 패턴으로 **실제 날짜 복원** (DAY 1 = 3월 23일) | 다음 단계의 날짜 기준 |
| 5 | `hoildayeffect2.py` | **M5, Favorita**, trans-prod | trans-prod **공휴일 달력** 생성 | `reports/holiday_calendar_trans.csv` |
| 6 | `finalmodel.py` | 위 결과물 | **최종 모델** 학습·예측·보정·예측 구간 | `forecast_share/`, `reports/final_model_report.md` |

---

## 3. 전처리 요약 (claudebuild.py)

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
│   └─ cache/
│       ├─ features_h1~7.parquet       ← 1~7일 후 예측용 피처 (finalmodel.py가 읽음)
│       ├─ panel.parquet               ← 상품 × 일 판매 패널 (finalmodel.py가 읽음)
│       ├─ trans_prod_raw.parquet      ← trans-prod 원본 거래 데이터 변환본 (claudebuild.py가 읽음, 외부 공개 금지)
│       └─ favorita_family_daily.parquet ← Favorita 일별 판매 요약 (hoildayeffect2.py가 읽음)
├─ reports/                  ← 최종 모델 입력 4개 + 성능 보고서
└─ forecast_share/           ← 팀원용 예측 결과 (forecast.csv, series_info.csv, README.md)
```

### reports/ 파일 안내

| 파일 | 만든 단계 | 내용 |
|---|---|---|
| `holiday_calendar_trans.csv` | 5 (M5·Favorita 활용) | DAY → 실제 날짜·공휴일 구간 대응표 (**입력, 지우면 안 됨**) |
| `weekday_phase_trans.csv` | 2 (M5·Favorita 활용) | DAY 1이 무슨 요일인지 7가지 후보별 상관계수 (**입력**) |
| `category_map.csv` | 2 | trans-prod 품목 ↔ Favorita 카테고리 대응 (**입력**) |
| `series_meta.csv` | 1 (전처리) | 시계열 목록: 핵심 상품/기타, 품목 경로, 학습 구간 판매일 수 (**입력**) |
| `final_model_report.md` | 6 | **최종 모델 성능**: 보정 방식별 점수, 공휴일 구간, 여름 공휴일 검증, 예측 구간 적중률, 보정 비율 |

※ `holiday_calendar_trans.csv`의 날짜는 복원 당시 기준인 **2005년**으로 적혀 있습니다. 2005년과 2016년은 월·일·요일 배치가 같아 구분할 수 없으므로, `finalmodel.py`가 결과를 낼 때 11년(4,018일)을 더해 **2016년 기준**으로 표시합니다. 두 날짜는 같은 DAY를 가리킵니다.

---

## 5. 실행 방법

**빠르게 (결과 재현만):** 캐시가 있으므로 `finalmodel.py`만 실행 (약 20분)
```bash
pip install pandas numpy lightgbm pyarrow
python finalmodel.py
```
실행 화면 첫 줄이 `달력: DAY 1 = 2016-03-23 (수요일)`이고, 1일 후 WAPE(보정A)가 71.737%면 정상입니다.

**처음부터 (전처리 포함):** 원본 데이터를 `data/`에 둔 뒤 2번 표의 1 → 6 순서로 실행
- trans-prod: `data/cache/trans_prod_raw.parquet`(포함됨) 또는 원본 `data/trans-prod.xlsx`
- M5: `data/sales_train_evaluation.csv/` 폴더에 `sales_train_evaluation.csv`, `calendar.csv`
- Favorita: `data/train_lite.csv`, `data/favorita-grocery-sales-forecasting/` 아래 `items.csv`, `holidays_events.csv`, `train.csv`
- 추가 패키지: `openpyxl`

※ 공유 드라이브 안에서 직접 실행하면 `forecast_share/`의 공유 결과가 덮어써집니다. 반드시 내려받은 개인 복사본에서 실행하세요.
※ `forecast.csv`를 엑셀로 열었다면 저장하지 말고 닫으세요. 날짜·숫자 형식이 바뀔 수 있습니다.

---

## 6. 더 자세한 설명

- 최종 모델 코드 해설 (핵심 코드와 설명): [링크 넣기]
- 최종 모델 코드 구조 발표 자료: [링크 넣기]

---

## FreshMate(싱싱비책) 사이트 연결 메모 (2026-12-04)

- 이 폴더는 김률리 정리본(`최종 모델 돌려보기(정리본)`)의 `finalmodel.py`(v2-final)를 그대로 씁니다.
- `forecast_share/forecast.csv`·`series_info.csv`는 정리본과 **예측값이 완전히 같고**, 날짜 표시만 다릅니다.
  사이트는 기존 표시 기준(DAY 1 = 2005-03-23, 예측 기간 2006-10-12 ~ 2007-02-28)을 유지합니다.
  정리본은 같은 DAY를 2016년 기준(+4,018일, 2017-10-12 ~ 2018-02-28)으로 표시합니다.
  → 이 폴더에서 `finalmodel.py`를 다시 실행하면 날짜가 2017년 기준으로 바뀌므로, 사이트 데이터를 재생성하기 전에 확인하세요.
- `claudebuild.py`는 사이트용으로 한 군데 수정(원본 엑셀이 없어도 `trans_prod_raw.parquet` 캐시로 실행)되어 있습니다.
- 사용자 업로드 학습(`scripts/new_data_pipeline.py`의 `fit_v2final`)은 이 파일의 비율 예측·조기 종료 규칙을 따릅니다.
- `claude_eda.py`, `category_shelf_life_v4.xlsx`는 사이트에서 쓰지 않아 삭제했습니다.
