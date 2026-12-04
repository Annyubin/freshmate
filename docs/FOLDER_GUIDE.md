# 싱싱비책(FreshMate) 폴더 안내

> 2026-12-04 기준. 파일 위치는 그대로 두고, 무엇이 어디에 있는지만 정리한 문서입니다.
> 안 쓰는 코드는 12-04에 정리했고, 아래에 적힌 파일은 모두 사이트·업로드·데모 재생성·테스트 중 하나에서 쓰입니다.

---

## 1. 한눈에 보기

| 폴더 | 역할 | 서버에 올라가나 |
|---|---|---|
| `src/` | 화면(React) | ✅ 빌드 후 `dist/` |
| `public/` | 화면 이미지, 데모 결과 데이터(`public/data/`) | ✅ |
| `scripts/` | 서버(API), 업로드 분석, 데모 결과 재생성 스크립트 | ✅ |
| `model/` | 모델 코드: 할인 β, SDP, 유통기한, 재고, 공휴일 | ✅ |
| `model/SCM_Project/` | **률리 수요예측 모델(v2-final)** + 원본 데이터·보고서 | ✅ |
| `model/results/` | 결과 표(β 표, 몬테카를로 결과·그래프) | ✅ |
| `초기재고/` | **팀원 재고 코드** (기본형 + 무작위 감소, 안전재고 k 탐색) | ✅ |
| `tests/` | 테스트 72개 (`python -m pytest -q tests/`) | ✗ |
| `sample-data/` | 업로드 시연·테스트용 CSV | ✗ |
| `docs/` | 인수인계·규칙 문서 | ✗ |
| `data/` | 로컬 실행 중 생기는 업로드·계정 데이터 (git 제외) | ✗ |
| `deploy/`, `Dockerfile`, `requirements.txt` | 배포 설정 (Render, Docker) | — |

---

## 2. 기능별로 어디에 있나

### 수요예측 (률리)
- `model/SCM_Project/claudebuild.py` — 전처리·특징 만들기(`make_features`)
- `model/SCM_Project/finalmodel.py` — 최종 모델 v2-final (LightGBM, 학습·예측)
- `model/SCM_Project/hoilday1.py`, `hoildayeffect2.py`, `evaluate.py` — 공휴일 처리·평가 보조
- `model/SCM_Project/forecast_share/` — 데모 예측 결과(정리본)
- `model/SCM_Project/data/category_shelf_life_v5.xlsx` — **유통기한 표**
- `model/SCM_Project/reports/` — 모델 보고서·점수 표

### 할인 반응 β (혜영언니)
- `model/beta_final.py` — 최종 β 추정식
- `model/final_beta_lookup.py`, `model/results/final_beta_table.csv`, `final_beta_items.csv` — β 표·조회
- `model/user_final_beta.py`, `merchant_discount_beta.py`, `discount_beta_pipeline.py`, `discount_beta_adapter.py` — 업로드 매장 β

### 동적 할인 (SDP)
- `model/model_b_sdp.py` — **SDP 본체** (역방향 귀납, 정책표)
- `model/dynamic_discount_pipeline.py` — 예측·재고·β를 모아 SDP 실행
- `model/demand_curve.py` — 7일 예측을 유통기한 길이로 늘리기
- `model/recent_discount.py` — 최근 할인 효과 보정 (1 − 최근 할인율)^β

### 재고 · 안전재고
- `초기재고/initial_stock.py`, `initial_stock_기본형_랜덤감소.py`, `safety_k_search.py` — 팀원 원본
- `model/team_initial_stock.py` — 팀원 코드를 사이트에 연결 (데모 재고, 날짜 계산)
- `model/safety_stock.py` — 안전재고 95% (q95 기반)
- `src/stockStatus.ts` — 화면의 권장 재고 수준·재고 빠듯·오늘 발주량 계산

### 유통기한 · 공휴일
- `model/shelf_life.py`, `model/shelf_life_review.py` — 유통기한 표 매칭, 승인·직접 입력, 바나나 철자 별칭
- `model/kr_holidays.py` — 한국 공휴일 달력 (업로드 전용)

### 사용자 업로드
- `scripts/upload_adapter.py` — 업로드 파일의 열 이름 자동 연결
- `scripts/new_data_pipeline.py` — **업로드 분석 전체** (전처리 → 예측 → 재고 → SDP → 대시보드)
- `docs/UPLOAD_DATA_RULES.md` — 업로드 데이터 만드는 규칙

### 서버 · 챗봇
- `scripts/local_api.py` — **서버 본체** (API, 로그인 확인, 업로드 실행)
- `scripts/pilot_date.py`, `pilot_item_discount.py` — 데모 날짜 바꾸기, 상품별 할인
- `scripts/chat_guard.py` — 챗봇(싱싱도사) 안전 문구
- `scripts/dev.mjs` — 로컬 개발 실행 (`npm run dev`)

### 화면 (`src/`)
- `SpecDashboard.tsx` — 전체 틀(메뉴, 홈, 예측 정확도)
- `OrdersPage.tsx`, `OrderPlanner.tsx` — 발주 상세
- `DiscountsPage.tsx` — 할인 상세
- `ProductDetail.tsx`, `ProductCatalog.tsx` — 상품 상세, 전체 상품
- `UploadAnalysis.tsx`, `ShelfLifeReview.tsx`, `StorePreferences.tsx` — 데이터 올리기, 유통기한 연결, 폐기비용 설정
- `StockCharts.tsx` — 홈 재고 그래프
- `OnboardingTour.tsx` — 사용 안내
- `datasetMode.ts` — 데모/내 매장 구분, 날짜·공휴일 표기

### 몬테카를로 검증 (보고서용, 사이트에는 없음)
- `scripts/mc_evaluation.py` → `model/results/mc_evaluation*.csv`, `mc_evaluation.png`, `mc_chart*.png`

---

## 3. 세 가지 흐름

**① 데모 (dunnhumby)**
`public/data/forecast-dashboard.json` 등 미리 만든 결과를 화면이 읽음 → 날짜를 바꾸면 `pilot_date.py`가 저장된 예측을 꺼냄, 할인은 `pilot-discounts.json.gz`

**② 사용자 업로드**
화면에서 파일 올림 → `local_api.py` → `upload_adapter.py`(열 연결) → `new_data_pipeline.py`(예측·재고·SDP) → 결과가 내 매장 화면에 표시

**③ 데모 결과 다시 만들기 (모델·재고·β가 바뀌었을 때, 내 PC에서)**
```
cd model && python scm_discount_bridge.py && cd ..
python scripts/build_team_safety_k.py      # 재고 바뀌었을 때
python scripts/build_final_beta_table.py   # β 바뀌었을 때
python scripts/sync_forecast.py
python scripts/build_pilot_history.py
python scripts/sync_dynamic_discount.py
python scripts/build_pilot_discounts.py    # 날짜별 할인 (오래 걸림)
python scripts/build_product_catalog.py
python scripts/mc_evaluation.py            # 발표용 검증
python -m pytest -q tests/
```

---

## 4. 주의
- 파일을 다른 폴더로 옮기면 `Dockerfile`, 스크립트의 경로 설정(`sys.path`), 테스트를 같이 고쳐야 함 → 폴더 재정리는 발표 후 권장
- 날짜별 할인(`pilot-discounts.json.gz`)은 2018-02-14~21만 전체 상품, 그 이전 날짜는 5개 상품만 계산돼 있음
- 커밋은 Windows의 GitHub Desktop에서 (리눅스 git은 줄바꿈 차이로 파일이 많이 바뀐 것처럼 보임)
