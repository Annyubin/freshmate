# 싱싱비책 대시보드

## dunnhumby 발표용 데모 범위

데모는 특정 대표 상품으로 제한하지 않습니다. 원본 예측 결과의 **829개 세부 시계열**을 검색 가능한 상품 도감에 표시하고, **182개 상품 분류**를 발주·할인 화면에서 탐색할 수 있습니다. 이 가운데 초기재고 계획은 160개, 가정한 할인 방법 비교는 102개에 있으며, 과거 할인 기록으로 별도 계산한 동적 할인 결과는 5개입니다. 각 화면은 결과가 없는 상품에도 그 이유를 표시합니다. 할인 비교는 가정에 따른 시뮬레이션이며 실제 매장 추천이나 원화 이익이 아닙니다.

상품 일러스트 19장은 데모용으로 생성한 둥근 점토 스타일 이미지입니다. 원본 상품 사진으로 오인하지 않도록 화면에 안내하며, 상품명 또는 분류에 맞춰 재사용합니다. 처음 로그인한 사용자는 폐기 처리비를 정가 대비 0%, 2%, 5%, 10% 중 하나로 선택할 수 있습니다. 이 비율은 사용자별로 보관되고 업로드 상품의 할인 계산에 적용됩니다. 금액 입력이 아니라 정가를 1로 둔 계산의 비율입니다.

## 직접 업로드해 볼 합성 데이터

[sample-data/synthetic_store_sales.csv](sample-data/synthetic_store_sales.csv)는 실제 고객 데이터가 아닌 가상의 매장 1곳, 상품 3개, 180일, 540행 판매 이력입니다. 주말 판매 증가와 일부 기간 할인 판매를 넣었고, 실제 매장처럼 판매량의 분산이 평균보다 크도록(음이항 노이즈) 만들었습니다. 받은 β 추정기(NB2)가 이 성질을 전제로 하기 때문입니다. 로그인 후 **데이터 올리기**에 이 파일을 올리고, 날짜 `date`, 품목 `item`, 매장 `store`, 판매값 `quantity`, 개당 가격 `price`, 할인 `discount`, 방문량 `traffic`, 분류 경로 `path`, 품목 분류 `commodity`가 자동 연결됐는지 확인하세요. 판매값 단위는 **실제 판매 개수**, 할인 컬럼 뜻은 **0~1 할인율**, 품목 카테고리는 **신선식품**으로 선택하세요. 유통기한을 확인할 수 없으면 임시 유통기한 **7일**을 입력하고 실행할 수 있습니다. 실행 결과는 예측·초기재고·할인 기록 계산의 흐름을 확인하는 용도이며, 합성 데이터에서 나온 정확도가 실제 매장 성능을 보장하지는 않습니다.

동일한 파일을 다시 만들려면 `python scripts/make_demo_upload.py`를 실행하세요. 이 스크립트는 고정 난수를 사용합니다.

기존 dunnhumby 데모의 예측 오차율은 140일 실제 판매 합계로 나눈 절대오차 합계입니다. 실제 판매 합계가 0이면 비율은 계산하지 않고 **계산 불가**로 표시합니다. 판매가 있었던 품목도 오차가 큰 경우가 있어 성능 개선은 별도의 검증 과제입니다.

WAPE를 원본 데이터와 재검산하려면 `python scripts/audit_forecast_wape.py`를 실행하세요. 원본 지표 파일의 분류 경로별 결과 181개와 화면의 상품명 묶음 결과 182개를 각각 대조합니다. 화면은 동일한 끝 상품명이 서로 다른 분류 경로에 있어도 합쳐 표시하므로 원본 경로별 지표나 핵심 단품 시계열의 모델 보고서와 숫자가 다를 수 있습니다. 이 차이는 계산 공식의 오류가 아니라 **집계 단위의 차이**입니다. 원본 `forecast_metrics.csv`의 `ALL_SERIES` WAPE는 35.806%로, 분류 경로별 하루 판매량과 예측량을 먼저 합친 평가입니다. `final_model_report.md`의 핵심 단품 h=1 WAPE 약 71.6%는 개별 단품 오차를 먼저 계산하므로 다른 지표입니다.

dunnhumby 원본의 h=1 모델을 현재 코드로 다시 학습·평가하려면 `python scripts/retrain_dunnhumby_check.py`를 실행하세요. 결과는 `data/runs/dunnhumby-recheck/`에 따로 기록되어 발표용 데모 파일을 덮어쓰지 않습니다. 전체 h=1~7을 재검증하려면 `--all-horizons`를 붙입니다. 개인 매장 모델에는 이 데이터가 들어가지 않습니다.

업로드한 상품이 유통기한 표에 없으면 **상품명과 유통기한 연결 확인**에서 해당 상품을 선택하고 실제 상품 표시·납품 정보를 확인한 일수(1~90일)를 직접 저장할 수 있습니다. `BANANAS`는 현재 기준표에 정확히 일치하는 행이 없으므로 다른 열대과일 값을 자동 적용하지 않습니다. 직접 입력한 값은 계정별로 저장되고 그 계정의 재고·할인 분석에만 사용됩니다.

## 내 매장 로그인 설정

Supabase 프로젝트의 **Project URL**과 **publishable key**(구형 프로젝트는 anon key)를 프로젝트 루트의 `.env`에 입력하세요. `.env.example`에 빈 칸이 준비돼 있습니다.

```dotenv
VITE_SUPABASE_URL=https://YOUR_PROJECT.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
```

Supabase 대시보드에서 Authentication → Providers → Email을 활성화하고 `npm run dev`를 다시 실행하세요. 회원가입 후 이메일 확인을 요구하도록 설정했다면 확인 메일을 완료해야 로그인할 수 있습니다. **service_role 키나 secret key는 이 칸에 넣지 마세요.** `VITE_` 값은 브라우저에 노출됩니다. 로그인 뒤에는 내 매장 화면에서 업로드와 분석 결과를 보고, dunnhumby 사례는 별도 데모 화면에서 봅니다. 로컬 실행은 `data/`에 사용자별로 저장하고, 아래 온라인 배포는 Supabase Storage에 저장합니다.

## 무료 온라인 배포 준비

온라인 실행은 [Dockerfile](Dockerfile)로 React 화면과 Python API를 한 Render Web Service에서 제공합니다. 서버의 `PORT`를 사용하고, 업로드 원본·최근 분석 결과·유통기한 승인은 Supabase의 비공개 `freshmate-data` 버킷에 사용자별로 저장합니다. 로컬 실행은 기존 `data/` 저장을 유지합니다.

1. Supabase **SQL Editor**에서 [deploy/supabase-storage.sql](deploy/supabase-storage.sql)을 한 번 실행합니다. 이 SQL은 비공개 버킷과 사용자별 읽기·쓰기 정책을 만듭니다.
2. 프로젝트를 GitHub 비공개 저장소에 올립니다. `.env`와 `data/uploads`, `data/runs`는 제외됩니다.
3. Render에서 **New → Web Service → GitHub 저장소 연결**, Runtime을 **Docker**, Instance Type을 **Free**로 선택합니다. 영구 디스크는 추가하지 않습니다.
4. Render Environment에 `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`를 입력합니다. 싱싱도사 답변을 사용하려면 서버 환경 변수 `UPSTAGE_API_KEY`도 입력하고 **Save, rebuild, and deploy**합니다. 이 키는 `VITE_` 접두사를 붙이거나 Git 저장소의 `.env`에 올리지 마세요. `FRESHMATE_CHAT_URL`과 `SCM_SOURCE_DIR`은 비워 둬도 됩니다. 공개 키 두 값은 Vite 빌드 시점에 필요합니다. 배포 화면에서 API 키 누락 안내가 보이면 Render Environment의 설정을 확인하세요.
5. 배포 주소가 나오면 Supabase **Authentication → URL Configuration**의 Site URL을 그 주소로 바꾸고 Redirect URLs에도 추가합니다. 회원가입·로그인 후 CSV 업로드와 할인 결과를 확인합니다.

Render 무료 인스턴스는 일정 시간 사용하지 않으면 잠들고 다시 켤 때 지연됩니다. 모델 학습이 무료 인스턴스의 메모리 한도를 넘으면 더 작은 입력으로 시험하거나 유료 컴퓨트가 필요할 수 있습니다. Supabase 무료 Storage는 총 1GB, 파일당 최대 50MB라 무료 서버의 메모리를 고려해 온라인 파일 한 개는 5MB로 제한합니다. 무료 프로젝트는 장기간 사용하지 않으면 일시 중지될 수 있습니다. 이 구성은 시제품용이며 여러 명이 동시에 무거운 예측을 실행하는 운영 환경은 아닙니다.

React·TypeScript·Vite 화면과 Python 수요예측·할인 모델을 **이 프로젝트 한 폴더**에서 관리합니다. 원본 `수요예측 - 산종설`의 실행 필수 코드는 `model/`에 모았습니다. 대시보드는 **2006-10-12~2007-02-28 과거 평가 자료**와 할인 정책 시뮬레이션을 사용합니다. 현재 매장의 실시간 매출·재고는 연결되어 있지 않습니다.

화면은 dunnhumby 과거 사례로 작동 방식을 보여주는 **체험 경로**와, 새 파일의 컬럼을 확인하고 예측해 보는 **업로드 실험 경로**로 구분합니다. 업로드 이력은 같은 계정의 이전 업로드와 누적하며, 개인 LightGBM은 이 계정의 매장 데이터만으로 학습합니다. 현재 한 계정은 한 매장 ID만 지원해 다른 매장 이력이 섞이지 않게 합니다. 생성된 모델은 로컬 실행 폴더 또는 비공개 Supabase Storage에 저장합니다. 배포와 남은 확장 범위는 [docs/ML_DEPLOYMENT.md](docs/ML_DEPLOYMENT.md)에 정리했습니다.

안내 캐릭터는 **싱싱도사**입니다. 메인 애니메이션과 생각 중·분석 완료 그림은 용량을 줄인 WebP로 표시합니다(원본은 `assets_src/`).

## 팀원에게 공유하기

공유드라이브에는 **`release/FreshMate-team-share.zip` 파일 하나**를 올리면 됩니다. 압축을 풀면 아래 구조의 `FreshMate/` 폴더 하나가 생깁니다.

```text
FreshMate/
  src/                 React 화면과 싱싱도사 컴포넌트
  public/              이미지와 과거 평가 스냅샷
  scripts/             로컬 API, 업로드 변환, 공유 ZIP 생성
  model/               SCM 수요예측 모델, 캐시, SDP 할인 시뮬레이터
  초기재고/             전달받은 원본 계산 코드와 참고 DOCX
  PIPELINE_INTEGRATION.md  팀원 모듈 연결 규약과 사용자별 확장 경계
  .env                 Upstage 설정 (키 포함 ZIP을 만든 경우)
```

현재 `.env`의 Upstage 키를 팀과 공유하기로 했다면, 프로젝트 루트에서 아래 명령으로 ZIP을 만드세요. `--include-env`를 빼면 키 없이 생성되고 팀원이 `.env.example`을 복사해 자기 키를 입력해야 합니다.

```powershell
python scripts/package_team.py --include-env
```

팀원은 ZIP을 풀고 `FreshMate/` 안에서 아래 명령을 실행합니다.

```powershell
python -m pip install -r requirements.txt
npm ci
npm run dev
```

`npm run dev`가 Vite 화면과 Python API를 함께 켭니다. 서버는 같은 폴더의 `model/`을 사용합니다. 다른 위치의 모델을 쓰려면 `.env`의 `SCM_SOURCE_DIR`을 바꾸고 서버를 다시 시작하세요. ZIP에 `.env`를 포함하면 API 키가 들어 있으니 공유드라이브의 접근 권한을 팀원으로 제한하세요. 원본 `.env`는 Git 공유에서 제외됩니다.

ZIP에는 `node_modules`, `dist`, 업로드 원본, 임시 실행 결과, Python 캐시가 들어가지 않습니다. 이들은 팀원 PC에서 설치하거나 실행 시 다시 생성됩니다. 원본 모델의 `forecast.csv`와 학습 캐시는 실행에 필요하므로 포함됩니다.

## 실행

로컬에서도 한 터미널에서 화면과 Python API를 함께 실행합니다. Python 의존성이 아직 없다면 `python -m pip install -r requirements.txt`를 먼저 실행하세요.

```powershell
npm ci
npm run dev
```

Vite가 출력한 로컬 주소를 여세요. Python API는 함께 실행되며 `127.0.0.1:8765`에서만 요청을 받습니다. 프런트엔드는 Vite 프록시를 통해 `/api`를 호출합니다. 모델 폴더는 기본적으로 `model/`이고, `.env`의 `SCM_SOURCE_DIR`로 변경할 수 있습니다. 화면만 실행하려면 `npm run dev:ui`를 사용합니다.

## 연결된 파이프라인

- **사례 예측으로 할인 다시 계산:** `scm_discount_bridge.py` 실행 → 동일 예측 기준일의 h=1~7 예측을 SUB_COMMODITY 이름별로 합산 → `category_shelf_life_v5.xlsx`에서 같은 이름의 최소 유통기한을 찾아 무할인 기준선 및 SDP 정책 2종을 몬테카를로 시뮬레이션으로 평가 → 대시보드의 대표 5개 품목 갱신.
- **기존 전처리 캐시로 재학습:** `model/SCM_Project/finalmodel.py` 실행 → 위 할인 시뮬레이션 → 대시보드 JSON 갱신.
- **친구 전처리부터 재생성:** `model/SCM_Project/claudebuild.py`로 패널·1~7일 특징을 다시 생성 → 원천 M5·Favorita가 있으면 `hoilday1.py`, `hoildayeffect2.py`로 공휴일 날짜·효과 재생성 → `finalmodel.py` → SDP → 대시보드 갱신. 원천 외부 데이터가 없으면 공휴일 재생성은 생략하고 저장된 `reports/` 결과를 사용하며 이 사실을 실행 로그에 표시합니다.
- 생성된 화면 데이터는 `public/data/forecast-dashboard.json`입니다. 데이터만 새로 동기화하려면 `python scripts/sync_forecast.py`를 실행하세요.

2026-10-29 전달받은 `SCM_Project/README.md`, `claude_eda.py`, `claudebuild.py`, `hoilday1.py`, `hoildayeffect2.py`, `evaluate.py`, `finalmodel.py`를 `model/SCM_Project/`에 포함했습니다. `evaluate.py`는 공휴일 효과·최종 모델에서 가져다 쓰는 평가 모듈이고 `claude_eda.py`(Favorita 품목 확인 보조 스크립트)는 사이트에서 쓰지 않아 2026-12-04 삭제했습니다. 2026-12-04 수요예측은 친구 정리본 `finalmodel.py`(v2-final) 결과로 교체했습니다(예측값 동일, 날짜 표시는 기존 2006~2007 기준 유지). README에 언급된 `cm5f` 소스와 원본 trans-prod·M5·Favorita 데이터는 전달되지 않았습니다. 요일 위상·카테고리 대응표와 공휴일 결과는 포함된 `reports/` 캐시를 사용합니다. 현재 `trans_prod_raw.parquet`가 있어 친구 전처리로 특징을 재생성할 수 있지만, 원천 데이터 전체를 처음부터 재현하는 상태는 아닙니다.

할인 정책은 SDP 동적 최적화 2종만 사용합니다. 무할인은 비교 기준선이며 추천 정책이 아닙니다. SDP가 가상의 일별 수요·재고 시나리오에서 기대 이익이 큰 할인율을 고르고, 몬테카를로 시뮬레이션이 정책 결과를 평가합니다. 시뮬레이션의 `profit`은 정가를 1로 정규화한 회차당 값이며 원화 수익이 아닙니다. 유통기한이 7일을 넘으면 8일째 이후 수요는 h=7 예측을 반복하는 가정입니다.

### 새 데이터 업로드

데이터 연결 화면에서 CSV, XLSX, Parquet 파일을 업로드할 수 있습니다(한 파일 최대 250 MB). `scripts/upload_adapter.py`가 날짜·품목·매장·판매값·가격·할인·방문량·분류 컬럼을 제안합니다. `.env`의 Upstage 키가 있으면 헤더와 **값의 자료형만** Solar에 보내 컬럼 매핑을 보완합니다. 사용자가 매핑과 판매값의 단위를 확인한 뒤에만 실행합니다.

`scripts/new_data_pipeline.py`는 새 데이터를 일별 시계열로 정리한 뒤 **친구의 `claudebuild.make_features` 함수**로 1~7일 특징을 만들고 `finalmodel.py`의 LightGBM 설정으로 학습합니다. 각 계정의 누적 판매 이력만으로 h=1~7 모델을 다시 학습하고 사용자별로 저장합니다. 같은 매장·상품·날짜를 다시 올리면 최신 업로드 값으로 교체합니다. 현재 분석은 누적 판매량 상위 5개 매장·품목 시계열의 최근 최대 730일, 각 시계열 최소 36일 이력을 대상으로 합니다. 마지막 28일 중 앞 14일로 개인 LightGBM과 해당 매장의 7일 평균을 비교하고, 뒤 14일로 선택 결과를 평가합니다. 이력이 짧으면 개인 데이터의 7일 평균을 사용합니다. 원본 dunnhumby 판매 행과 미국 공휴일 특징은 개인 모델 학습에 사용하지 않습니다. 실제 매장 정확도는 업로드별 검증 결과로 확인해야 합니다.

초기재고는 팀 초기재고 파이프라인(`초기재고/` 폴더를 그대로 불러옴)을 `model/team_initial_stock.py`로 연결해 계산합니다. W = min(유통기한, 7)일, 초기재고 = 올림(최근 W일 판매합 평균 + k × 표준편차)이고, k는 마진 40%·원가 60% 가정으로 과거 이력에서 품절·폐기 비용이 가장 작은 값을 고릅니다(데모는 `model/results/team_safety_k.json`, 업로드는 매장 자기 이력). 신선도에 따른 수요 감소는 초기재고가 아니라 할인 SDP 단계에서 반영합니다. 가격탄력성 β는 팀원 최종 β 코드(`model/beta_final.py`)로 계산합니다.

판매값이 이미 **개수**이면 그대로 사용합니다. 매출액이면 실제 개당 가격으로 나눕니다. 정규화된 값이면 원래 개수로 되돌릴 배율을 사용자가 입력해야 합니다. 배율을 모르면 분석을 시작하지 않습니다. `freshretail`의 `sale_amount`는 전역 정규화 값이므로 원래 개수나 배율 없이 할인 시뮬레이터에 넣을 수 없습니다. 판매 개수로 확인된 경우에는 같은 예측 시점의 h=1~7 예측과 최근 28일 원본 모델 오차로 `q_h1`~`q_h7`·`sigma_e`를 만듭니다. `q_base`는 h=1과 같습니다. 유통기한 매핑이 있는 품목에만 SDP 시뮬레이터를 실행합니다. 현재 가격 탄력성·원가·폐기비와 초기재고 대체 공식의 안전계수는 가정입니다.

현재 사례의 유통기한은 `model/SCM_Project/data/category_shelf_life_v5.xlsx`의 **`category 재분류` 시트, `유통기한(일)` 열**에서 `SUB_COMMODITY` 이름만으로 찾습니다. 같은 이름에 값이 여러 개면 빈 값을 제외한 **가장 짧은 유통기한**을 적용합니다. 사례 할인 계산은 같은 SUB_COMMODITY의 여러 원본 경로를 합쳐 한 번 실행하며, 경로별 예측 평가는 유지합니다. 이름이 없거나 값이 모두 비어 있으면 예측은 유지하고 할인 시뮬레이션만 생략합니다. SDP는 하루 단위라 소수 일수는 내림하며 원래 소수 값도 결과 CSV에 남깁니다. 업로드 실험은 매장·품목별 계산을 유지하면서 유통기한 조회에 같은 이름 규칙을 적용합니다. 이는 매장별 실측 유통기한 검증을 대신하지 않습니다.

### 유통기한 이름 매핑 검토

파이프라인 화면의 **상품명과 유통기한 연결 확인**에서 dunnhumby 사례의 미매칭 SUB_COMMODITY를 검토할 수 있습니다. 업로드 화면에서도 상품명 컬럼을 고른 뒤 같은 검토창을 열 수 있습니다. 이름이 정확히 일치하면 자동 사용하고, 다르면 `LLM 후보 제안` 또는 직접 후보 선택으로 **참고표의 실제 행·유통기한**을 확인한 뒤 승인합니다. LLM은 후보를 제안할 뿐 값을 만들거나 자동 적용하지 않습니다. 승인 후 사례는 `사례 예측으로 할인 다시 계산`, 업로드는 분석 실행을 해야 새 결과에 반영됩니다. 승인 취소도 가능합니다.

승인 기록은 로컬 `data/shelf_life_approvals.json`에 저장해 다음 분석에서도 재사용합니다. 참고표의 최소 유통기한 값이 바뀌면 승인값을 자동 적용하지 않고 재검토 대상으로 돌립니다. 이 파일은 팀 공유 ZIP에 포함되지 않습니다. 현재 로컬 시제품에는 사장님별 로그인·분리 저장소가 없으므로 **같은 PC의 업로드 승인 기록은 공유**됩니다. 실제 다중 사용자 서비스에서는 승인 기록을 인증된 사장님별로 분리해야 합니다. 후보 제안 요청에는 선택한 상품명과 참고표의 품목·유통기한 정보가 Upstage로 전송되지만 판매 이력 행은 전송되지 않습니다. 키가 없거나 LLM 요청이 실패해도 참고표에서 직접 고를 수 있습니다.

연결 검증은 `python -m unittest discover -s tests -p 'test_shelf_life_*.py'`로 실행합니다. 바나나 등 참고표에 같은 이름이 없는 품목은 사람이 승인하기 전까지 예측만 제공됩니다.

업로드와 실행 결과는 이 웹 프로젝트의 `data/uploads/`, `data/runs/`에 저장되고 Git에서 제외됩니다. 홈의 5개 품목 지표는 원래 2006–2007 파일럿 자료이며, 새 업로드 결과는 데이터 연결 화면의 별도 결과 영역에 표시됩니다. 업로드 분석은 상품별 h=1~7 수요와 초기재고 계획을 표시합니다. 유통기한이 매핑되지 않으면 검토창에서 승인하거나 임시 유통기한을 입력할 수 있습니다. 임시 입력값은 결과에 가정으로 표시됩니다.

## Upstage 챗봇 연결

싱싱도사는 독립 화면과 모든 화면의 하단 채팅 버튼에서 열 수 있습니다. `.env`의 `UPSTAGE_API_KEY`와 `UPSTAGE_MODEL`을 로컬 서버가 읽어 Upstage Solar에 요청합니다. 직접 만든 API를 사용하려면 기존 `FRESHMATE_CHAT_URL` 설정을 사용합니다. API 키는 브라우저에 넣지 마세요. [Upstage의 공식 Chat Completions 문서](https://console.upstage.ai/api/chat)를 기준으로 연결했습니다.

싱싱도사는 화면에 나온 예측·재고·할인 자료만 근거로 하오체로 답하도록 설정했습니다. 분석과 무관한 질문 및 직접적인 발주·할인 결정 요청은 서버에서 먼저 분류해 범위를 안내하거나 수치만 중립적으로 설명합니다. 화면에서도 응답에 남은 Markdown 기호를 제거합니다.

소개, 선택 상품의 예측 오차, 초기재고 계산, 할인 정책별 이익 질문은 선택한 분석 결과를 근거로 Solar가 답변을 생성합니다. 업로드 분석 결과가 없을 때는 기존 사례를 사용한다고 밝히도록 지시합니다. 서버는 현재 질문 하나와 선택한 분석 결과만 전달하고, Solar의 SSE 텍스트 조각을 `/api/chat/stream`으로 곧바로 중계해 채팅창에 이어 붙입니다. 범위 밖 질문과 직접적인 발주·할인 결정 요청에는 서버의 고정 안전 안내를 사용합니다.

어느 화면에서든 오른쪽 아래 싱싱도사 버튼으로 작은 채팅창을 열 수 있고, 창 윗부분을 드래그해 옮길 수 있습니다. 채팅창의 확장 버튼으로 전체 화면을 열 수 있으며, 두 화면은 같은 대화 내용을 공유합니다. 홈 인사와 업로드 안내에도 싱싱도사가 표시됩니다.

요청 예시:

```json
{"messages":[{"role":"user","content":"바나나 예측 오차는?"}],"context":{"item":"BANANAS","elasticity":1.5}}
```

응답은 `{"answer":"답변 내용"}` 형식이어야 합니다. `FRESHMATE_CHAT_URL`이 없으면 `.env`의 Upstage 설정을 사용합니다.

`scripts/local_api.py` 또는 챗봇 규칙을 수정한 뒤에는 실행 중인 `npm run dev`를 종료하고 다시 실행해야 Python 서버에 새 코드가 반영됩니다. 화면이 이전 서버를 감지하면 재시작 안내를 표시합니다.

## 싱싱도사 이미지

- `public/characters/singsing-main.gif`: 홈과 채팅 버튼의 메인 애니메이션
- `public/characters/singsing-thinking.png`: 질문 대기·분석 중 정지 이미지
- `public/characters/singsing-done.png`: 답변·분석 완료 정지 이미지
- `src/SingsingCharacter.tsx`: 화면별 이미지 선택
