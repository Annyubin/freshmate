# 작업 인수인계 (2026-11-26)

## 완료된 작업 (커밋 dfc30b8, origin/master에 push됨)
- 할인 β 계산 경로 변경: 거래 행만 쓰던 기존 경로 → `SCM_Project` 일별 패널(`model/SCM_Project/data/cache/panel.parquet`, 판매 0인 날 포함) → 제공받은 추정기(`discount_beta_pipeline.py` 기반, `model/merchant_discount_beta.py`, `model/panel_discount_beta.py`, `model/discount_beta_adapter.py`) → 할인 시뮬레이션
- 판매 0인 날의 할인율은 원자료에 없음 → 마지막 관측 할인율(ffill, 0~0.9 clip)을 참고용으로 사용
- 결과: 160개 품목 중 72개 β 계산 가능, 47개 5~30% 할인 선택, 88개는 β 없음 → 추천값 미표시
- APPLES GALA (BULK&BAG): β ≈ 1.93, 2007-02-20 추천 20% (이전 사이트 값 β 0.072 / 0%)
- 제공받은 결과표의 1.724와는 차이 있음 (원인 미확인)
- 날짜별 조회가 예전 0% 결과 저장 파일을 읽지 않도록 수정
- 테스트 48개, `npm run build` 통과 (이전 세션 기준)

## 2026-11-26 추가 작업 (메모리 수정, 커밋 대기)
- 배포 확인: https://freshmate-zaye.onrender.com 의 `forecast-dashboard.json`에는 새 값(β 1.93, 20%) 반영됨
- 문제: `/api/pilot/item-discount` 호출 시 502 → 서버 재시작(503). 로컬 재현 시 요청 1건 최대 메모리 약 640MB, Render 무료(512MB) 초과
- 수정: 선택 품목의 commodity 행만 읽음(`scripts/pilot_item_discount.py`), 패널도 commodity·날짜 필터로 읽음(`model/panel_discount_beta.py`), 문자열 열을 사전 인코딩으로 읽음, `pilot_date.build` 캐시 8→2, Dockerfile에 `MALLOC_ARENA_MAX=2 ARROW_DEFAULT_MEMORY_POOL=system`
- 결과: 최대 메모리 약 405~418MB(서버 import 포함), APPLES GALA β 1.93·20% 동일, 테스트 48개 통과

## 2026-11-26 추가 작업 2 (파이프라인 연결 점검, 커밋 대기)
- 데모 전체 품목 검증: 기준일 2007-02-21·2007-02-20·2006-12-19에서 182개 품목 모두 오류 없음. 기준일은 저장된 결과와 182개 전부 일치(ok 72, β 없음 88, 유통기한/예측 없음 22)
- 홈 대시보드 날짜별 할인(`/api/pilot/discount`)이 빈 목록만 반환하던 문제 → `pilot-discounts.json.gz`를 새 추정기로 139개 날짜 재생성하고 다시 연결(날짜당 화면 대상 5개 품목, 품목별 계산 API와 결과 일치)
- 업로드 경로 버그 2개 수정 (`scripts/new_data_pipeline.py`)
  1. `main()`에서 `output` 생성 전에 표시 이름 코드가 실행돼 모든 업로드가 실패(UnboundLocalError, 커밋 f6e2184에서 발생) → 결과 저장 직전으로 이동
  2. β 입력에서 판매 0인 날이 빠지던 문제 → 데모와 같은 규칙(판매 0인 날 포함, 할인율은 직전 관측값 ffill, 0~0.9)
- 업로드 전 구간 테스트 추가: `tests/test_upload_pipeline_end_to_end.py` (예측 → β → SDP → 할인 추천)
- 옛 β 추정기 코드 삭제: `discount_beta_pipeline.py`의 `_design_matrix`, `_fit_negative_binomial`, `estimate_discount_betas`. 테스트는 제공 추정기 기준으로 교체
- 파일 정리: `LOGO.png`(public/logo.png와 동일), `new_character/`의 중복 3개(public/characters와 동일), `docs/desktop.ini`, Word 임시 파일 삭제. `.gitignore`에 `desktop.ini`, `~$*` 추가
- 그대로 둔 것: `초기재고/`(팀원 원본), `model/stages/`(TEAM_HANDOFF의 팀원 연결 규약), README에 적힌 보조 스크립트, `new_character/`의 GIF 2개(사이트에서 쓰지 않지만 원본 그림)
- 테스트 48개 통과
- 주의: 이 저장소 작업 폴더는 윈도우 줄바꿈(CRLF)이라 리눅스 git에서는 수백 개 파일이 수정된 것처럼 보임. 커밋은 윈도우에서 할 것

## 남은 작업
1. 위 수정 커밋·push (윈도우에서, Render 자동 배포)
2. 배포 후 `/api/pilot/item-discount?date=2007-02-20&item=APPLES%20GALA%20(BULK%26BAG)`가 200과 20%를, `/api/pilot/discount?date=2007-02-20`이 BANANAS 15% 등을 돌려주는지 확인. 업로드 화면에서 sample-data/synthetic_store_sales.csv로 할인 추천까지 나오는지 확인
3. 여전히 메모리 초과면: 유료 인스턴스(Starter, 512MB→2GB 확인 필요) 또는 `pilot-history.json.gz`(파싱 시 약 120MB) 경량화
4. (선택) β 1.93 vs 결과표 1.724 차이 원인 확인

## 참고
- `docs/~$ 기획 및 디자인 명세서.docx` 삭제 표시는 Word 임시 잠금 파일이라 커밋하지 않아도 됨
- 검증 명령: `python -m pytest -q`, `npm run build`

## 새 β(가격탄력성) 코드를 받았을 때 교체 순서
β 추정은 아래 세 곳에서 호출된다. 새 코드는 반환 표의 열(commodity, sub_commodity, final_beta, beta_source)을 유지하면 SDP 쪽은 손대지 않아도 된다.
1. 추정기 교체: `model/merchant_discount_beta.py`(받은 추정기 원본) 교체 또는 새 함수 추가
   - 열 이름 변환: `model/discount_beta_adapter.py`(업로드 경로), `model/panel_discount_beta.py`(데모 경로)
2. 입력 전처리가 바뀌면
   - 데모: `model/panel_discount_beta.py`의 `estimate_for_date` (현재 SCM_Project panel.parquet, 판매 0인 날 포함, 직전 할인율)
   - 업로드: `scripts/new_data_pipeline.py`의 history_rows 생성부
3. 데모 결과 다시 만들기
   - `python scripts/sync_dynamic_discount.py` → `public/data/forecast-dashboard.json`, `discount-beta-table.json`
   - `python scripts/build_pilot_discounts.py` → `public/data/pilot-discounts.json.gz` (139개 날짜, 오래 걸림)
   - 품목별 계산 API(`/api/pilot/item-discount`)는 요청 때 계산하므로 1·2만 바뀌면 자동 반영
4. 검증: `python -m pytest -q`, 기준일 182개 품목 오류 없음, 엑셀 값과 비교
5. 커밋은 윈도우에서 → Render 자동 배포 → `/api/pilot/item-discount`, `/api/pilot/discount` 응답 확인

## 2026-11-26 업로드 분석 메모리 (Render 무료 512MB)
- 사이트에서 업로드 분석 시 예측 학습 직후 서버가 재시작됨(메모리 초과 추정). 원인: 서버가 데모 캐시(~450MB)를 든 채로 분석 프로그램(~240MB, pandas·scipy·statsmodels를 다시 로드)을 따로 실행
- 수정(`scripts/local_api.py`): 분석 시작 전 데모 캐시 비우기(`release_demo_memory`), 리눅스에서는 서버를 fork해 라이브러리를 공유(`run_upload_pipeline`). 윈도우 로컬은 기존 subprocess 방식 유지
- 측정: 서버+분석 합계 최대 약 700MB → 약 300MB, 결과는 기존 방식과 동일
- 사이트 재확인 필요: 업로드 → 분석 완료 → 사용자 대시보드, Supabase 저장(history.csv.gz, models/)

## 2026-11-26 사용자용 대시보드·챗봇 분리
- 사용자 화면: `src/SpecDashboard.tsx`를 `mode="demo" | "user"`로 공용화 (`src/main.tsx`에서 로그인 시 user 모드). 예전 `src/UserDashboard.tsx` 삭제
  - user 모드: 데이터는 `/api/upload/status`의 `result.dashboard`, 메뉴 홈·발주·할인·상품·정확도·데이터 올리기, 날짜 선택 없음, 할인 상세에서 실제 재고·유통기한·정가로 재계산(`/api/upload/discount`)
  - 화면 라벨은 `src/datasetMode.ts`(DatasetContext)로 데모/내 매장 구분
- 파이프라인: `scripts/new_data_pipeline.py`의 `build_user_dashboard`가 업로드 결과를 데모와 같은 Item 형식으로 출력 (`output["dashboard"]`). 예전 결과에는 없으므로 다시 분석 필요
- 챗봇: `scope="user"`는 로그인 사용자 본인 결과만 사용(`chat_guard.user_context`), 결과가 없으면 데모 수치를 쓰지 않고 업로드를 안내. 데모는 `scope="pilot"`
- 할인 표시: 원가율 가정 대신 "정가 유지(0%) 대비 차이"로 표시 (`src/discountView.ts`). 추천 할인율은 원가와 무관(모든 할인율에서 원가가 같음). 데모는 정가 1 기준 상대값

## 2026-11-26 샘플 파일 재생성
- 기존 샘플은 노이즈가 작아 분산<평균 → 받은 NB2 추정기가 바나나에서 수렴 실패 → β 추정 불가
- `scripts/make_demo_upload.py`를 음이항(감마-포아송, shape 12) 노이즈로 변경 후 재생성 → 세 품목 모두 sub β (사과 1.985, 당근 1.305, 바나나 1.680)
- 보류: 추정기에서 NB 실패 시 포아송 대체 규칙 — β 담당자에게 상황 확인 후 결정

## 2026-11-26 사용자 화면 UI 점검 (내일 할 일, 아직 미수정)
배포 6b1c753 기준, 테스트 계정 + 새 샘플로 확인. 우선순위 순.

### 높음
1. 상단 메뉴 가로 스크롤 (`src/SpecDashboard.tsx` header): user 모드에서 이메일·데모·로그아웃이 nav 줄에 들어가 넘침. 모바일(375px)에서는 로그아웃이 화면 밖. → 계정 영역을 brand 줄 오른쪽으로 분리
2. 상품 상세 "넉넉하게: —–—개" (`ProductDetail.tsx`, 파이프라인 `build_user_dashboard`): 업로드 결과에 quantiles 없음. → 검증 잔차 sigma로 q90/q95 = q + z·sigma·√h(근사) 생성, 또는 범위 UI 숨김. 예측 정확도 그래프의 "준비 범위" 범례도 같은 원인
3. 데모 문구가 user 화면에 그대로 노출
   - 상품 상세: "PRODUCE · dunnhumby 과거 사례" 하드코딩, "할인 방법 비교" 카드(세 가지 할인 가정·정가 1 상대값 설명) → user에선 숨기거나 문구 교체
   - 예측 정확도: "이 데모에는 실제 발주 기록이…"
   - 할인 상세: "상품과 날짜를 고르면", "선택한 날짜의 모의 추천 할인율", 필터 "과거 가정 실험 0"
   - 홈: "3개 상품 분류 중", "선택한 날짜의 예측", 필터 "할인 비교"(policies 기준이라 user에선 항상 0개)
   - 공휴일: user는 공휴일 미연결인데 "원본 예측의 공휴일 주의 표시가 없습니다"로 표시 → "국내 공휴일 정보 미연결"
4. 모바일 카드 오른쪽 잘림 (홈 '발주부터 확인할 상품' 안내 문장 등)

### 중간
5. 발주 상세 유통기한 출처가 "유통기한 규칙 가정"으로 표시 (shelfLifeSource 값이 `category_shelf_life_v5.xlsx:...`, `approved_alias:...`, `user_fallback_assumption` 인데 화면은 demo 값 기준으로 매핑) → 출처 라벨 매핑 추가
6. 할인 비교 금액에 단위 없음: user는 최근 관측 정가(원) 기준이라 "원" 표시 필요. 재계산 전 기본값이 "준비 목표·최근 가격 시나리오"라는 안내도 할인 상세에 필요
7. 발주 상세 준비량 비교 "모의 이익 … 정가 1, 원가율 60%" (`OrderPlanner.tsx`): user에서도 원가율 가정 사용 → 할인처럼 기준 대비 표시로 바꿀지 결정
8. 예측 정확도에 업로드 분석의 전체 검증 결과(14일 WAPE, 7일 평균 vs LightGBM 비교 = `result.evaluation`) 미표시 → 카드 추가
9. 데이터 올리기 화면에 예전 결과 표(예측·재고·할인 검토)가 대시보드와 중복 → 접기 또는 요약만
10. 챗봇 추천 질문 "할인 정책별 이익을 설명해 줘"가 user에선 부적절 → user용 질문 세트

### 확인 필요
11. 데모 챗봇 숫자 오류: 데모 BANANAS 내일 예측 45.4개인데 "100개"로 답한 적 있음(오차율 18.1%는 정확). 같은 질문에 45.4로 맞게 답한 적도 있어 LLM 변동으로 추정(확실하지 않음). `chat_guard.pilot_context`가 넘기는 값과 프롬프트 확인 필요
12. 배포 주의: Render가 커밋을 "Deployed"로 표시했는데 실제로는 이전 코드가 돌던 적 있음 → 배포 후 `/assets/index-*.js` 해시가 바뀌었는지 확인, 안 바뀌면 "Clear build cache & deploy"

## 2026-11-27 팀원 새 β 코드(v2) 시험 결과 — 아직 미연결
- 파일: `docs/teammate_v2/discount_beta_pipeline_v2.py`, `docs/teammate_v2/model_b_sdp_v2.py` (원본 보관용, 사이트 코드 아님)
- v2 방식: category_shelf_life_v5.xlsx로 재분류(제외 항목 시트는 없음→무시), 상품×매장×일 판매 있는 날만(0 판매일 없음), NB GLM(alpha=1 고정)+주차·요일 더미, 직접 사용 아니면 Commodity β를 0~3으로 잘라 사용(추정 불가 없음), SDP는 department까지 매칭
- 전체 dunnhumby로 실행: 34초, 최대 메모리 약 1.6GB(무료 서버 512MB 초과 → 서버 실시간 실행 불가, 미리 계산해 파일로 두어야 함)
- 결과 115개 sub: sub_direct 12, commodity_fallback 103. final β=0이 34개(음수 Commodity β를 0으로 자름: APPLES −0.206, CITRUS −0.327, TROPICAL FRUIT −0.321, VEGETABLES - ALL OTHERS −0.149). β>0 중앙값 0.34
- 엑셀 값 재현 안 됨: GALA(PRODUCE) raw −0.265(p 0.064) → 최종 0 (엑셀 1.724), APPLES Commodity −0.206 (엑셀 1.532)
- 결정 필요: 팀원 확인 후 연결 여부. 연결 시 데모는 β표 사전 계산(sync 스크립트), 업로드는 사용자 파일에 DEPARTMENT/분류가 없을 수 있어 매핑 규칙 필요

### 2026-11-28 처리 결과 (UI 점검 1~10번 수정, 배포 후 화면 확인 필요)
1. 메뉴 넘침: user 모드 계정 영역(이메일·데모·로그아웃)을 로고 줄 오른쪽 `.spec-account-bar`로 이동, 모바일은 이메일·기준일 숨김
2. 예측 범위: `build_user_dashboard`가 검증 잔차 sigma로 q90=q+1.2816σ, q95=q+1.6449σ 근사(모든 horizon 같은 σ) 생성, 상품 상세에 "14일 검증 오차로 계산한 근사 범위" 안내. 다시 분석해야 반영
3. 데모 문구: 상품 상세 라벨·할인 방법 비교 카드(user 숨김)·공휴일 문구, 정확도 발주 기록 문구, 할인 상세 소개·추천 라벨·필터, 홈 '상품 분류'·'선택한 날짜'·'할인 비교' 필터
4. 모바일 잘림: 650px 이하 `.spec-home-bottom` minmax(0,1fr), 표 행 줄바꿈 허용
5. 유통기한 출처: OrdersPage `shelfLabel`(표/임시 입력/규칙 가정)
6. 원 단위: 할인 상세(user)·업로드 할인 표 금액에 '원'
7. 발주 준비량 비교: user는 원가 정보가 없어 '모의 이익' 숨기고 예상 잔량만 비교(준비량 순 정렬). 데모는 그대로
8. 예측 정확도: user에 마지막 14일 검증 카드(전체 WAPE, 7일 평균, LightGBM) 추가. dashboard에 `evaluation` 포함
9. 데이터 올리기: 결과가 있으면 요약 + '내 매장 대시보드 보기' 버튼만(`UploadAnalysis compact`), 실행 로그에서 statsmodels 경고 줄 숨김
10. 챗봇 추천 질문: user용 세트
- 남은 것: 11(데모 챗봇 숫자 변동), 12(배포 확인 습관), 팀원 β v2 연결 결정

## 2026-11-28 팀원 최종 β 코드 연결 (완료)
- 원본: `docs/teammate_final/` (discount_beta_pipeline_final.py, model_b_sdp_final.py, 팀원 미리보기 CSV)
- `model/beta_final.py` = 팀원 최종 β 파이프라인 원본 그대로(머리 주석 3줄만 추가, 테스트가 원본과 같은지 검사)
- 데모: `scripts/build_final_beta_table.py`로 미리 계산(전체 기간 1회, 약 45초·2.3GB, 서버에서는 실행 안 함)
  → `model/results/final_beta_table.csv`(125행), `model/results/final_beta_items.csv`(데모 상품명→최종 분류 연결 141개)
  → `model/final_beta_lookup.py`가 이 표를 읽어 sync·날짜별·품목별 할인 계산에 사용. pilot-discounts.json.gz 139일 재생성
  - 결과: 준비 재고가 있는 160개 중 140개 할인 계산, 20개는 최종 분류표에 없어 β 없음. GALA 1.532(품목군 사전값)→30%, 바나나 BANANA 0.147→0%
- 업로드: `model/user_final_beta.py` — 매장 자료(판매 있는 날)에 최종 규칙 적용, 직접 사용 조건 미달이면 같은 이름의 dunnhumby 상품 β(`dunnhumby_sub`) 사용, 없으면 최종 규칙 fallback. 샘플 기준 메모리 약 245MB
- SDP: 사이트 SDP(model_b_sdp.py) 유지 — 원본과 계산 동일(검증됨). β는 위 표에서 양수로 들어옴
- 팀원 CSV와 차이: 팀원 CSV는 BANANA 행 없음·노란양파 2줄·유기농 양파 분류가 최종 코드와 다름(이전 버전 출력으로 추정) → 최종 코드 출력 사용
- 팀원 파일 자체 테스트 4번(β=0이면 할인 없음)은 β 항상 양수 규칙 때문에 실패 — 결과 영향 없음, 팀원에게 전달 필요
- β 출처 라벨: `src/discountView.ts` betaSourceLabel

## 2026-11-28 β v3(경량)로 교체
- 원본: `docs/teammate_v3/` (discount_beta_pipeline_v3.py, model_b_sdp_v3.py). `model/beta_final.py` = v3 원본 그대로
- v3: 회귀에서 주차·요일 더미 제거(할인항만), 표본 부족 Sub는 회귀 생략 → 전체 데모 약 10초·약 700MB(이전 45초·2.3GB)
- 서버 512MB라 데모는 여전히 사전 계산: build_final_beta_table.py → sync_dynamic_discount.py → build_pilot_discounts.py(약 3분)
- 변화: 출처 바뀐 분류 4/125, 오이 1.816→0.476(2007-02-20 오이 20%→0%), 망고 1.584→0.537, 유기농 열대과일 0.337→0.834
- 팀원 SDP v3 자체 테스트 4번(β=0) 여전히 양수 규칙과 충돌 — 결과 영향 없음

## 2026-11-28 데모 UI 수정 요청 반영 + 홈 투두리스트 개편
- 화면 날짜: `/api/time`(서버, 한국 시간) → 헤더·발주·할인·정확도 제목에 "오늘 M.D" 표시, 1분마다·창 포커스 시 다시 확인. 데이터의 예측 기준일 선택기(2007년)는 데이터 날짜라 유지
- 홈: 발주/할인 확인 목록 2개(각 5개, 상품 일러스트·태그)만 남김. 주요 상품·처음 준비할 재고·선택 상품 펼침 영역 삭제
- 일러스트: `public/illustrations/*.svg` 35개 + `src/productAssets.ts` illustrations 패턴(사진 없는 품목용)
- 할인 상세: 필터 '전체'만, 컬럼 '추천 할인율', 할인율별 가로 비교(예상 이익 %·예상 판매량·예상 폐기량)
  - 판매량·폐기량은 `model_b_sdp.py` 같은 점화식으로 계산(오늘 그 할인율, 이후 최적 정책 가정) → `sales_by_discount`, `waste_by_discount`. 추천값·가치(V,Q)는 변경 없음, 몬테카를로로 검증(tests/test_sdp_sales_waste.py)
- 발주 상세: 실제 발주량 계산 입력·안내 문구 삭제. 상품 상세: 발주 상태·할인 방법 비교 삭제
- 정확도: '최근 7일 예측량'(직전 7일 예측 합계), 업로드는 검증 오차가 있을 때만 오차율 카드 표시
- 전체 상품: `scripts/build_product_catalog.py` dedupe — (유형, 이름) 같은 시계열은 최근 30일 판매 최다 1개만, 나머지 id는 `variants` (829 → 288)
- '모의' 문구 제거(화면·챗봇 프롬프트·할인 메시지), 'dunnhumby 데모' → '데모'

## 2026-11-30 Render 대역폭(Hobby 5GB/월) 절감
- 이미지: `scripts/optimize_images.py` → category-photos·characters를 WebP로(장당 약 1.5MB → 3~10KB, 캐릭터 GIF 3MB → 296KB). 원본은 `assets_src/`(배포 안 됨). 로고 logo.webp(11KB), 파비콘 favicon.png(5KB)
- 서버(`scripts/local_api.py` serve_static): /assets/* 1년 캐시(immutable), 이미지 7일 캐시, html·/data는 no-cache + ETag(변경 없으면 304, 0바이트). 텍스트 파일·API JSON gzip 압축(대시보드 JSON 2MB → 255KB, JS 312KB → 96KB)
- 화면: forecast-dashboard.json 캐시 무시 파라미터 제거, /api/time 확인 주기 10분 + 창 포커스
- 첫 방문 전송량 추정: 약 14MB → 약 0.7MB, 재방문은 대부분 304(추정치, 배포 후 Render Metrics로 확인)

## 2026-11-30 초기재고를 팀 초기재고 파이프라인(초기재고/)으로 교체
- 이전 사이트(`model/inventory_plan.py`, 예측 + 1.65σ√유통기한)는 팀 방식이 아니었음 → 교체
- 팀원 코드: `초기재고/` 폴더를 사본 없이 직접 import (Dockerfile에 COPY 추가). 팀원이 파일을 고치면 이 폴더만 덮어쓰고 재생성 순서대로 다시 실행
- 연결: `model/team_initial_stock.py`
  - W = min(유통기한, 7), S = ceil(최근 W일 판매합 평균 + k_W × 표준편차), 0 미만 방지(팀 코드)
  - 판매 이력: 데모 `panel.parquet`(시계열 → 상품명 합계, DAY 1 = 2005-03-23), 기준일까지만 사용
  - k: `safety_k_search.select_k`, 마진 40%·원가 60%(r=0.67), 데모는 첫 선택일(2006-10-11) 이전 이력으로 1회 선택 → `model/results/team_safety_k.json` (`python scripts/build_team_safety_k.py`)
    - 결과: 전체 0.5, W별 {2:-0.3, 3:-0.2, 4:-0.2, 5:0.1, 7:0.6}
  - 업로드: 매장 자기 이력으로 k 선택(실패 시 k=0 + 경고)
- 신선도: 초기재고 단계에는 없음(팀 설계). 할인 SDP 단계의 수요 감소 g(t)로 반영
- 재생성 순서: build_team_safety_k → sync_forecast → sync_dynamic_discount → build_pilot_discounts
- 영향: 초기재고 중앙값 이전의 0.66배, 계획 상품 160→158(최근 판매 없음 2개), 할인 추천 감소(기준일 30% 20개→6개)

## 2026-11-30 혼동 파일 정리
- 삭제: model/inventory_plan.py(옛 95% 초기재고), model/stages/·TEAM_HANDOFF.md·tests/test_initial_inventory.py(옛 팀원 연결 규약·초기재고 초안), model/panel_discount_beta.py(옛 β), src/AccuracyDetails·HistoricalEvaluation·TermGuide(+css, 미사용), docs/teammate_v2·teammate_final(v3로 대체), release/ 옛 공유 zip, dist 임시 파일
- 업로드 파이프라인 점검(샘플): 예측(LightGBM/7일 평균) → 유통기한 매핑(v5 또는 임시 입력) → 팀 초기재고 → 최종 β → SDP(판매·폐기 포함) → 대시보드 모두 연결 확인(5.5초, 243MB)

## 2026-12-02 몬테카를로 효과 검증(오프라인)
- `scripts/mc_evaluation.py`(새 파일) → `model/results/mc_evaluation.csv`, `mc_evaluation_summary.csv`, `mc_evaluation.png`. 테스트 `tests/test_mc_evaluation.py`
- 139개 × 1,000회, 할인 없음 vs SDP, 공통 난수, β 민감도 ×0.5/1.0/1.5. 사이트에는 미연결
- 결과: β×1.0 평균 이익 +3.8%, 하위5% +11.4%, 폐기 −20% / β×0.5 −0.2%, 폐기 −13% / β×1.5 +5.8%
- 결과 정리: Project 문서 `claude/MC_EVALUATION_RESULTS.md`

## 2026-12-03 초기재고: 데모 혼돈형 시나리오 + 업로드 k ≤ 0
- 팀원 새 파일: `초기재고/safety_k_search.py`(k_max 기본 0 → 평균보다 많이 잡지 않음), `초기재고/initial_stock_{기본형,과잉형,미달형,혼돈형}.py`(계산 동일, k 기본값만 다름)
- 데모: `scripts/build_team_safety_k.py`가 `initial_stock_혼돈형.py`의 기본값을 읽어 `model/results/team_safety_k.json` 작성(3일 +3.0 / 4일 −0.2 / 5일 +3.0 / 7일 0, 그 외 0). 자동 선택 안 함
- 업로드: 기존대로 매장 이력으로 자동 선택, 새 safety_k_search로 k ≤ 0
- plan에 `kSource`(scenario_혼돈형 / auto_select) 추가, 발주 상세 "계산 방법 자세히"에 시연용 설정 안내
- 데모 재생성(대시보드·기준일·날짜별 139일), 몬테카를로 재실행: β×1.0 이익 +1.3%, 하위5% +5.2%, 폐기 −6.7%
- 기준일 할인 분포: 0% 129 · 10% 2 · 20% 2 · 30% 6. 예: 바나나 126→253개, 오이 64→136개, GALA 60→47개(0%)
