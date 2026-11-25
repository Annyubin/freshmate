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
