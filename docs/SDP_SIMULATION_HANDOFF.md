# SDP 동적 할인 · 시뮬레이션 정리 작업 인수인계 (2026-11-30)

새 대화에서 이 문서만 읽고 SDP·시뮬레이션 로직을 이해·정리할 수 있도록 만든 문서입니다.
다른 파일을 처음부터 다 열어볼 필요 없이, 아래 "파일 지도"에서 필요한 파일만 여세요.

### 대화별 역할 (중요)
- **새 대화**: SDP 동적 할인율 계산과 시뮬레이션 **로직을 정리·설명**하는 용도(보고서·발표용 정리). 코드는 고치지 않음
- **기존 개발 대화**: 실제 **코드 수정**은 여기서 진행
- 아래 "결정이 필요한 것"은 팀원들과 상의 후 정함

---

## 0. 새 대화 시작용 문장 (복사해서 쓰기)

> 산종설 FreshMate(싱싱비책) 사이트의 SDP 동적 할인율 계산과 시뮬레이션 로직을 정리하고 싶어.
> `docs/SDP_SIMULATION_HANDOFF.md`(또는 Project 문서 `claude/SDP_SIMULATION_HANDOFF.md`)를 먼저 읽어줘.
> 코드는 고치지 않고, 로직을 이해하기 쉽게 정리하는 게 목적이야. 필요한 파일만 열어서 확인해줘.

---

## 1. 작업 환경과 규칙 (꼭 지킬 것)

- 프로젝트 폴더(사용자 PC): `C:\Users\Yubin\Desktop\4-1 프젝\산종설 - 웹 사이트용`
  - 원격 셸에서는 `$HOME/mnt/산종설 - 웹 사이트용`
- 배포: Render 무료(Docker), 사이트 `https://freshmate-zaye.onrender.com`
  - **메모리 512MB 한도** → 무거운 계산(전체 데모 β, k 선택)은 미리 계산해 파일로 넣고 서버는 읽기만 함
  - **대역폭 월 5GB(Hobby)** → 이미지 WebP·캐시·gzip 적용 완료. 큰 파일을 새로 화면에 올리지 말 것
  - 배포 확인: 사이트의 `/assets/index-*.js` 이름이 바뀌었는지 확인. 안 바뀌면 Render에서 "Clear build cache & deploy"
- 커밋: **사용자가 Windows GitHub Desktop에서 직접** 함. 작업 끝나면 한국어 Summary/Description을 드릴 것
  - Windows 사본이 CRLF라 리눅스 git에서 수백 개 파일이 "수정됨"으로 보임(내용 변경 아님)
- 빌드 확인: `src`를 `$HOME/buildtest`로 복사해 거기서 `npm run build` (Windows node_modules엔 rollup 리눅스 바이너리 없음)
  - 타입 검사는 프로젝트 폴더에서 `node_modules/.bin/tsc --noEmit -p .` 가능
- 테스트: 프로젝트 폴더에서 `python -m pytest -q` (현재 **51개 통과**)
- 백그라운드 실행은 셸 호출이 끝나면 죽음 → 3분 이하 작업은 foreground + `timeout`으로 실행
- 사용자 선호: 개조식·간결, 불확실하면 "확실하지 않음/추측입니다" 표시, 근거 제시
- 데모(dunnhumby)는 항상 남겨 둘 것. 데모 챗봇과 사용자 챗봇은 서로 다른 데이터만 씀

---

## 2. 전체 파이프라인 한눈에

```
판매 이력 ─┬─ ① 수요예측(LightGBM, h=1~7) ──────────────┐
           ├─ ② 유통기한 매핑(category_shelf_life_v5) ──┤
           ├─ ③ 초기재고(팀 초기재고/, W일 평균 + k·σ) ─┼─▶ ⑤ SDP 할인 계산 ─▶ ⑥ 화면(할인 상세·홈·상품 상세)
           └─ ④ 가격탄력성 β(팀 v3 코드) ────────────────┘
```

| 단계 | 데모(dunnhumby) | 사용자 업로드 |
|---|---|---|
| ① 예측 | `model/SCM_Project/forecast_share/forecast.csv`(미리 계산) → `model/results/scm_project/forecast_params.csv` | `scripts/new_data_pipeline.py`가 매장 자료로 LightGBM 학습 |
| ② 유통기한 | `forecast_params.csv`의 `shelf_life_days`(v5 표), 없으면 `초기재고/shelf_life_rules.csv` 키워드 규칙(가정) | `model/shelf_life_review.resolve()` → v5 / 사용자 승인 별칭 / 직접 입력 일수 / 임시값 |
| ③ 초기재고 | `model/team_initial_stock.py` (`초기재고/` 직접 import), k는 `model/results/team_safety_k.json` | 같은 모듈, 매장 자기 이력으로 k 선택 |
| ④ β | `model/beta_final.py`(팀 v3 원본) 미리 계산 → `model/results/final_beta_table.csv`, `final_beta_items.csv` → `model/final_beta_lookup.py` | `model/user_final_beta.py`가 서버에서 직접 계산(+dunnhumby 같은 상품 β 빌려쓰기) |
| ⑤ SDP | `model/dynamic_discount_pipeline.py` → `model/model_b_sdp.py` | 같음 |

---

## 3. SDP 핵심 (model/model_b_sdp.py)

### 3-1. 문제 정의
- 상태 `(t, I)`: t = 남은 유통기한(일, L..1), I = 재고(개)
- 행동 d ∈ {0, 5, 10, 15, 20, 30}% (`DISCOUNTS`)
- 수요 X ~ Poisson( q(h) · g(t) · exp(β · (−ln(1−d))) ), h = L−t+1
  - q(h): 할인 없는 예측 수요. 예측은 7일까지라 L>7이면 마지막 값으로 채움(`demand_curve.expand_forecast`)
  - **신선도 g(t) = 1 − ((L−t)/L)^2** (`freshness_beta=2.0`, 가정값)
  - β: 할인 반응계수(④). 할인율 변환 −ln(1−d)는 β 회귀식과 같음
- 판매 S = min(I, X), 못 판 수요는 소실
- 보상 = 정가 × (1−d) × S, 종료(t=0) 시 남은 재고 × 폐기비 w(정가의 5%) 차감
- 원가는 매몰비용 → 할인 결정에 영향 없음(화면 이익 계산에서만 차감)

### 3-2. 풀이
- 역방향 귀납(Bellman). `V_0(I) = −w·I`, `V_t(I) = max_d E[보상 + V_{t−1}(I−S)]`
- 기대값을 **정확히 계산**(몬테카를로 아님). 합성곱(`np.convolve`)으로 벡터화 → 빠름
- 동률이면 낮은 할인 선택
- `I_max` = 현재 재고(파이프라인에서 `I_max=inventory`로 넘김)

### 3-3. 출력 (`decide(t, I)` → `SDPDecision`)
- `discount_percent`: 추천 할인율
- `value_by_discount`: 할인율별 남은 기간 기대 가치(매출 − 폐기비)
- `gain_vs_no_discount`: 정가 유지 대비 증가분
- **`sales_by_discount`, `waste_by_discount`**: 할인율별 기대 판매량·폐기량 (오늘 그 할인율, 이후는 최적 정책 가정). 같은 점화식으로 계산, 판매+폐기 = 재고. `tests/test_sdp_sales_waste.py`가 몬테카를로와 비교 검증

### 3-4. 팀원 원본과의 관계
- 팀원 최신 SDP: `docs/teammate_v3/model_b_sdp_v3.py` (β는 `docs/teammate_v3/discount_beta_pipeline_v3.py`)
- 사이트는 `model/model_b_sdp.py` 사용. 수식·결과는 원본과 같음(이전에 검증). 차이는 벡터화와 판매·폐기 계산 추가
- 원본 자체 테스트 4번(β=0이면 할인 없음)은 "β 항상 양수" 규칙과 충돌 → 결과 영향 없음, 팀원에게 전달 필요

---

## 4. SDP 래퍼 (model/dynamic_discount_pipeline.py)

`run_dynamic_discount_pipeline(history, future, inventory, metadata, refresh_beta=True, beta_table=None)`
- future: `date, store_id, product_id, q_base` (h=1..7)
- inventory: `store_id, product_id, current_inventory, remaining_shelf_life, price, (disposal_cost_rate)`
- metadata: `product_id, commodity, sub_commodity, shelf_life_days, (cost_rate)`
- β 표를 넘기면 그대로 사용(현재 모든 호출이 `beta_table=` 사용)
- 출력 행: `recommended_discount_percent, value_by_discount, sales_by_discount, waste_by_discount, expected_value, gain_vs_no_discount, stockout_risk_percent, final_beta, beta_source, status(ok/beta_unavailable/out_of_stock), message`
  - `value_by_discount`에서 원가(가격×원가율×재고)를 뺀 값을 저장

### 호출 위치와 SDP 입력값

| 호출 | 파일 | 재고 | 남은 유통기한 | 정가 | 폐기비 |
|---|---|---|---|---|---|
| 데모 기준일 | `scripts/sync_dynamic_discount.py` | 초기재고 | 유통기한 전체 | 1.0 | 0.05 |
| 데모 날짜 변경 | `scripts/pilot_date.py` (LIVE_ITEMS 5개만 실시간), 나머지는 `public/data/pilot-discounts.json.gz` 미리 계산 | 그날 초기재고 | 유통기한 전체 | 1.0 | 0.05 |
| 데모 상품별 즉시 계산 | `scripts/pilot_item_discount.py` (`/api/pilot/item-discount`) | 초기재고 | 유통기한 전체 | 1.0 | 0.05 |
| 업로드 기본 | `scripts/new_data_pipeline.py` | 초기재고 | 유통기한 전체 | 최근 관측 가격 | 사용자 설정(기본 0.05) |
| 업로드 다시 계산 | `scripts/local_api.py` `/api/upload/discount` | **사용자 입력** | **사용자 입력** | **사용자 입력** | 사용자 설정 |

### 유통기한이 "상황에 맞게" 들어가는가? (확인 결과)
- 데모·업로드 기본값은 **항상 "방금 입고됨"(남은 유통기한 = 유통기한 전체)**으로 SDP를 돌림
  - 실제 재고의 입고일을 모르기 때문. 날짜를 바꿔도 재고가 나이 들지 않음
- 상황 반영은 업로드 화면의 "내 매장 상황으로 다시 계산"(현재 재고·남은 유통기한·정가 입력)에서만 됨
- 유통기한 값 자체: 데모는 v5 표 103개 + 키워드 규칙(가정) 78개 + 바나나 별칭 1개
  - 2026-11-30에 `forecast_params.csv` 출처가 v4로 남아 있던 것을 v5로 다시 생성(값 변화는 GREEN ONIONS 1개: 없음 → 7일)
- 업로드: v5 정확 일치 → 사용자 승인 별칭 → 직접 입력 → 임시값 순. 바나나는 v5에 "BANNANA" 오타라 자동 매칭 안 됨(검토 창에서 승인 필요)

---

## 5. 사이트 안의 "시뮬레이션" 5종 (정리 대상)

| # | 이름 | 위치 | 하는 일 | 상태 |
|---|---|---|---|---|
| A | SDP 기대값 계산 | `model_b_sdp.py` | 할인율별 가치·판매·폐기 정확 계산(1회 입고분, 재발주 없음) | **현재 추천 할인율의 근거** |
| B | 재고 흐름 예측선 | `sync_forecast.projected_inventory`, `pilot_date`, `new_data_pipeline` 안 | 할인 없이 예측×신선도만큼 매일 팔린다고 본 재고 감소선(`baseInventoryPath`) | 발주 상세 "내일 예상 잔량" 게이지에 사용 |
| C | 팀 초기재고 원장 시뮬레이션 | `초기재고/initial_stock.simulate`, `inventory_ledger.py`, `safety_k_search.py` | W일마다 S까지 재발주, 선입선출, 유통기한 지나면 폐기 | **k 선택에만 사용**. 할인과 연결 안 됨 |
| D | 예전 고정 탄력성 정책 실험 | `model/results/scm_project/comparison.csv`(정적 파일) | No Discount / B-SDP(e=1.5) / B-SDP(e=1.0) 몬테카를로 결과 | **오래된 자료**: v4 유통기한·옛 95% 초기재고 기준, 생성 코드 없음. 할인 상세 "예전 가정 실험 보기"에만 표시 |
| E | 검증용 몬테카를로 | `tests/test_sdp_sales_waste.py` | A의 판매·폐기 기대값 검증 | 테스트 전용 |

### 신선도 g(t)에 들어가는 유통기한 확인 (2026-11-30)
- 기본 계산(데모 기준일·날짜별·업로드 기본): 상품별 매핑 유통기한 = 초기재고 계획 유통기한 = SDP 남은 유통기한, **139개 전부 일치**. 바나나 3일, GALA 7일, 치즈 28일 등 상품별로 다르게 들어감
- **버그: 업로드 "다시 계산"에서 남은 유통기한을 입력하면 신선도가 틀림**
  - `dynamic_discount_pipeline.py`가 `SDPDynamicMarkdown(curve, life=남은 유통기한)`으로 넘겨서 SDP의 L이 "전체 유통기한"이 아니라 "남은 기한"이 됨
  - `local_api.py` `/api/upload/discount`도 metadata `shelf_life_days`에 남은 기한을 넣음
  - 결과: 유통기한 7일 중 2일 남은 상품도 g = 1(갓 입고)로 계산. 맞는 값은 g = 1 − ((7−2)/7)² ≈ 0.49
  - 고칠 방향: SDP에 전체 유통기한(L_total)을 따로 받아 신선도는 `1 − ((L_total − t)/L_total)^2`, 예측 인덱스는 "오늘부터 며칠째"(R − t)로 분리. 기본값 L_total = 남은 기한이면 지금 결과와 동일. 업로드 다시 계산은 분석 결과의 상품 유통기한(`inventoryPlans.shelfLifeDays`)을 L_total로 사용

### 정리할 때 결정이 필요한 것
1. **D(예전 실험) 처리**: 화면에서 빼거나, 지금 파이프라인(팀 초기재고 + 최종 β + SDP)으로 다시 만들거나
2. **A와 C의 연결**: 팀 `초기재고/pipeline.py`는 매일 루프(⑤예측 → ⑥할인 `discount_fn` 훅 → ⑦평가)를 설계해 둠. SDP를 `discount_fn`으로 끼우면 "할인 정책을 실제 판매 이력으로 굴려본 성과(충족률·폐기율·이익)"를 낼 수 있음 → 발표용 시뮬레이션 결과로 적합(추측: 아직 연결 안 됨)
   - 주의: SDP는 "1회 입고분, 재발주 없음" 모델이고 팀 원장은 "W일마다 재발주"라 상태 정의를 맞춰야 함
3. **남은 유통기한 가정**: 항상 "방금 입고"로 둘지, 원장(C)의 입고 묶음별 남은 기한(`remaining_life`)을 SDP 상태로 넘길지
4. **신선도 지수 2.0, 폐기비 5%, 원가율 60%**: 모두 가정값. 근거 문구를 어디에 둘지
5. `simulationBatches` 설정값(업로드 config)은 현재 아무 데서도 쓰지 않음

---

## 6. 화면에서 SDP 결과를 쓰는 곳

- `src/discountView.ts`: `discountRows()`(할인율별 예상 이익 %·판매량·폐기량), `betaSourceLabel()`
- `src/DiscountsPage.tsx`: 할인 상세(추천 할인율 컬럼, 할인율별 가로 비교, 예전 가정 실험 접기, 업로드 다시 계산)
- `src/SpecDashboard.tsx`: 홈 "할인부터 확인할 상품"(추천 할인 있는 상품 먼저, 그다음 남은 유통기한 짧은 순), 타입 정의(`DynamicDiscount`, `Item.simulation`)
- `src/ProductDetail.tsx`: 추천 할인율 카드
- `src/UploadDiscountDecisions.tsx`: 업로드 분석 결과 표
- `scripts/chat_guard.py`: 챗봇 근거 데이터(할인·초기재고 설명 문구)

---

## 7. 결과 다시 만들기 (순서 중요)

```
python scripts/build_team_safety_k.py      # (초기재고 k, 초기재고/ 바뀔 때만)
python scripts/sync_forecast.py            # 대시보드 기본(예측·초기재고) — 할인 결과는 지워짐!
python scripts/sync_dynamic_discount.py    # 기준일 할인(SDP)
python scripts/build_pilot_discounts.py    # 날짜별 할인 139일치 (약 3분, foreground로)
python -m pytest -q
```
- β를 바꿨으면 맨 앞에 `python scripts/build_final_beta_table.py`
- 유통기한 표를 바꿨으면 맨 앞에 `cd model && python scm_discount_bridge.py`(forecast_params.csv 재생성)
- **sync_forecast만 돌리고 멈추면 할인 결과가 빈 상태로 남음** → 반드시 sync_dynamic_discount까지

---

## 8. 현재 수치 (2026-11-30 기준, 회귀 확인용)

- 데모 계획 상품 158개, 할인 계산 139개
- 기준일(2007-02-21) 추천 분포: 0% 124 · 5% 1 · 10% 4 · 20% 4 · 30% 6
- 날짜별 139일(LIVE 5개 품목): 0% 562 · 5% 9 · 10% 9 · 15% 12 · 20% 12 · 30% 24
- 예: 바나나 초기재고 126개(W=3, k=−0.2), β 0.134 → 0% / GALA 60개, β 1.532 → 20%
- 업로드 샘플(sample-data/synthetic_store_sales.csv): 사과 20%, 바나나 0%, 당근 30%

---

## 9. 관련 파일 지도

| 파일 | 역할 |
|---|---|
| `model/model_b_sdp.py` | SDP 본체 |
| `model/dynamic_discount_pipeline.py` | SDP 입력 정리·출력 행 생성 |
| `model/demand_curve.py` | 7일 예측을 유통기한 길이로 늘림 |
| `model/team_initial_stock.py` | 팀 초기재고 연결(`초기재고/` 직접 import) |
| `초기재고/` | 팀원 초기재고 원본(수정 시 이 폴더만 덮어쓰기) |
| `model/beta_final.py`, `docs/teammate_v3/` | 팀원 β v3(사이트 사본·원본) |
| `model/final_beta_lookup.py`, `model/user_final_beta.py` | 데모 β 표 조회 / 업로드 β 계산 |
| `scripts/sync_dynamic_discount.py`, `pilot_date.py`, `pilot_item_discount.py`, `build_pilot_discounts.py` | 데모 SDP 실행 |
| `scripts/new_data_pipeline.py`, `scripts/local_api.py` | 업로드 SDP 실행, API |
| `tests/test_sdp_sales_waste.py`, `test_dynamic_discount_pipeline.py`, `test_pilot_item_discount.py`, `test_pilot_date.py` | SDP 관련 테스트 |
| `docs/SESSION_HANDOFF.md` | 전체 작업 이력 |

---

## 10. 아직 남은 일(다른 주제)

- 팀원에게 전달: SDP 원본 테스트 4번 충돌, 업로드 β "dunnhumby 같은 상품 β 빌려쓰기"는 사이트 쪽 규칙
- 업로드 유통기한 바나나 오타(BANNANA) 자동 매칭은 보류(사용자가 괜찮다고 함)
- 내 매장 계정의 저장된 분석은 예전 초기재고 방식 → 사용자가 다시 분석하면 갱신
- 미커밋: 날짜 API(`?t=` 404) 수정, 초기재고 설명 단순화, forecast_params v5 재생성, sync_dynamic_discount 라벨 수정
