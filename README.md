# 싱싱비책 (FreshMate)

신선식품 소상공인을 위한 **수요예측 기반 발주·동적 할인 추천 웹 서비스**입니다.
판매 파일을 올리면 상품별 1~7일 수요를 예측하고, 권장 발주량과 오늘의 할인율(SDP)을 계산해 대시보드로 보여 줍니다.

- 배포 주소: https://freshmate-zaye.onrender.com
- 산업공학종합설계 팀 프로젝트 (황혜영 · 김률리 · 유자은 · 안유빈)

---

## 1. 주요 기능

| 화면 | 내용 |
|---|---|
| 홈 | 오늘 먼저 확인할 발주 상품·할인 상품, 재고 흐름 그래프 |
| 전체 상품 | 상품 도감, 내일 예상 판매와 7일 예측 |
| 발주 상세 | 상품별 예상 판매 · 현재 재고 · 오늘 권장 발주량 |
| 할인 상세 | 할인율(0~30%)별 이익 · 판매 · 폐기 비교와 추천 할인율 |
| 상품 상세 | 7일 수요예측과 범위, 공휴일·주말 표시 |
| 예측 정확도 | 지난 예측과 실제 판매 비교 |
| 데이터 올리기 | 내 매장 판매 파일 업로드 → 자동 분석 |
| 싱싱도사 | LLM 챗봇(Upstage Solar). 분석 결과를 근거로 추천 이유를 설명 |

화면은 두 가지입니다.
- **데모 화면:** 외국 공개 판매 데이터(dunnhumby)로 미리 계산한 결과. 예측 기준일을 바꿔 가며 볼 수 있습니다.
- **내 매장 화면:** 로그인 후 올린 판매 파일로 계산한 결과. 데모와 같은 구성입니다.

---

## 2. 파이프라인

```text
판매 데이터 정리 → 수요예측(LightGBM, 1~7일) → 유통기한 연결 → 할인 반응 β 추정
        → 권장 발주량(W일 평균 + 95% 안전재고) → SDP 동적 할인 → 대시보드
(검증) 몬테카를로 시뮬레이션: 할인 없음 vs SDP, 상품당 1,000회
```

| 단계 | 내용 | 주요 파일 |
|---|---|---|
| 수요예측 | LightGBM · Tweedie, 입력 25개, 1~7일 후 시점별 학습, 예측 구간 | `model/SCM_Project/finalmodel.py`, `claudebuild.py` |
| 공휴일 | 데모는 미국 달력, 업로드는 한국 공휴일(설·추석 등) | `model/kr_holidays.py` |
| 유통기한 | 상품명 → 유통기한 표 연결, 없으면 사장님 직접 입력 | `model/shelf_life_review.py`, `model/SCM_Project/data/category_shelf_life_v5.xlsx` |
| 할인 반응 β | 음이항 회귀, 유의하지 않으면 상위 분류 β 사용 | `model/beta_final.py`, `model/final_beta_lookup.py` |
| 초기재고·안전재고 | W = min(유통기한, 7), W일 판매 평균 + 95% 안전재고 | `model/team_initial_stock.py`, `초기재고/` |
| SDP 동적 할인 | 상태(남은 기한, 재고), 행동 0·5·10·15·20·30%, 역방향 귀납으로 정책표 계산 | `model/model_b_sdp.py`, `model/dynamic_discount_pipeline.py` |
| 몬테카를로 평가 | 데모 140개 상품 × 1,000회, 같은 난수로 할인 없음과 비교 | `scripts/mc_evaluation.py`, 결과 `model/results/` |

**SDP 수요 모델:** 하루 수요 X ~ Poisson(λ), λ = 수요예측 × 신선도 × 할인 효과
- 신선도 g = 1 − ((L − t)/L)² (L: 전체 유통기한, t: 남은 일수)
- 할인 효과 = (1/(1 − d))^β
- 보상: 매일 할인가 × 판매량, 판매 종료 시 남은 재고 × 폐기비(기본 정가 5%)를 뺌
- 가정: 한 번 입고한 물량만 판매(재발주 없음), 원가는 매몰비용, 날마다 수요 독립

---

## 3. 내 매장 데이터 올리기

- 형식: CSV · 엑셀 · Parquet
- 크기: 배포 서버 5MB, 로컬 250MB
- 판매 기록 36일 이상 필요, 판매량 상위 **15개 상품** 분석 (`FRESHMATE_MAX_ITEMS`로 변경 가능)
- 상품명은 **영어**로 넣어 주세요 (유통기한 표가 영어 기준)
- 컬럼(날짜·상품·판매량·가격·할인 등)은 LLM이 자동으로 찾아 주고, 사용자가 확인 후 실행
- 자세한 규칙: [docs/UPLOAD_DATA_RULES.md](docs/UPLOAD_DATA_RULES.md)

시연·테스트용 파일은 `sample-data/`에 있습니다.
- `demo_store_full.csv`: 5개 상품, 약 400일 (만들기: `python scripts/make_demo_upload_full.py`)
- `test_15items.csv`: 15개 상품 테스트용
- `synthetic_store_sales.csv`: 3개 상품 간단 예시

---

## 4. 실행

### 로컬

```powershell
python -m pip install -r requirements.txt
npm ci
npm run dev
```

`npm run dev`가 화면(Vite)과 Python API(`127.0.0.1:8765`)를 함께 켭니다. 화면만 볼 때는 `npm run dev:ui`.

`.env` (예시는 `.env.example`)

```dotenv
VITE_SUPABASE_URL=https://YOUR_PROJECT.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
UPSTAGE_API_KEY=...        # 싱싱도사·컬럼 인식용 (브라우저에 노출 금지)
```

service_role / secret 키는 넣지 마세요. `.env`는 Git에 올리지 않습니다.

### 테스트

```powershell
python -m pytest -q tests
```

### 데모 결과 다시 만들기

| 목적 | 명령 |
|---|---|
| 데모 예측 화면 데이터 | `python scripts/sync_forecast.py` |
| 데모 날짜별 할인 결과 | `python scripts/build_pilot_discounts.py` |
| 몬테카를로 평가 | `python scripts/mc_evaluation.py` |

---

## 5. 배포 (Render 무료 + Supabase)

1. Supabase SQL Editor에서 [deploy/supabase-storage.sql](deploy/supabase-storage.sql) 실행 (사용자별 비공개 저장소)
2. Render → New Web Service → 이 저장소 연결, Runtime **Docker**, Instance **Free**
3. Render Environment에 `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`, `UPSTAGE_API_KEY` 입력
4. Supabase Authentication → URL Configuration에 배포 주소 등록
5. `main`에 push하면 자동 배포

무료 서버는 512MB RAM · 0.1 CPU라, 한 번에 15개 상품·파일 5MB로 제한했습니다. 오래 쓰지 않으면 잠들어 첫 접속이 느릴 수 있습니다.

---

## 6. 폴더 구조

```text
src/          화면 (React · TypeScript · Vite)
public/       이미지, 데모 결과 데이터(public/data/)
scripts/      API 서버(local_api.py), 업로드 분석, 데모 재생성
model/        수요예측(SCM_Project/), β, SDP, 유통기한, 재고, 공휴일
초기재고/      팀원 재고 계산 코드
tests/        테스트
sample-data/  업로드 시연용 CSV
docs/         규칙·인수인계 문서
deploy/       Supabase 설정
```

파일별 자세한 설명은 [docs/FOLDER_GUIDE.md](docs/FOLDER_GUIDE.md)를 보세요.

---

## 7. 한계

- 예측은 최대 7일, 공휴일처럼 드문 상황은 학습 표본이 적음
- 재고는 한 번 입고한 물량만 다룸 (재발주·여러 입고 묶음 미반영)
- 할인 후보는 0~30%로 제한, 큰 할인에서의 손님 반응은 미검증
- 몬테카를로 평가는 모델과 같은 포아송 가정을 사용 (실제 매장 판매로 검증하지 않음)
- 신선도 지수·폐기비·원가율 등 일부 값은 가정값
