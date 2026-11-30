# 싱싱비책 파이프라인

## 설치와 실행

```bash
npm install
python -m pip install -r requirements.txt
npm run dev
```

로컬 API는 `127.0.0.1:8765`, 화면은 `localhost:5173`이다. 서버 코드를 바꾼 뒤에는 `npm run dev`를 종료하고 다시 실행한다. 사례 결과를 파일로 다시 만들려면 아래 순서로 실행한다.

```bash
cd model
python scm_discount_bridge.py
cd ..
python scripts/sync_forecast.py model
python scripts/sync_dynamic_discount.py
```

화면의 **사례 체험**은 dunnhumby 과거 거래와 `SCM_Project/finalmodel.py` 예측을 사용한다. `scm_discount_bridge.py`는 미래 일별 기본 수요와 과거 예측 오차를 정리한다. `team_initial_stock.py`는 팀 초기재고 규칙(최근 W일 판매합 평균 + k × 표준편차, W = min(유통기한, 7))으로 **초기재고 계획**을 만든다. 이는 매장의 실제 보유 재고가 아니다. `sync_dynamic_discount.py`는 예측 기준일 이전 거래만으로 β를 추정하고 이 계획 재고를 넣어 할인 **시나리오**를 계산한다. 정가는 원화가 아닌 가격 지수 1, 원가율은 미입력 시 60% 가정이다. 결과는 `public/data/forecast-dashboard.json`에 기록된다.

**내 데이터로 예측하기**는 `upload_adapter.py`의 컬럼 매핑을 확인한 뒤 `new_data_pipeline.py`가 일별 패널과 1~7일 예측, 과거 오차, 초기재고 계획, 할인 β를 만든다. `model/discount_beta_pipeline.py`는 상품·주차·요일 효과가 포함된 음이항 회귀를 사용한다. 충분하고 유의한 Sub β는 직접 쓰고, 최소 표본만 충족하면 Empirical-Bayes 부분 풀링을 하며, 그 밖에는 Commodity β를 사용한다. 둘 다 추정 불가하면 추천을 내지 않는다. 할인 없는 날짜와 판매 0일을 함께 기록해야 추정 품질이 좋아진다. 업로드 이력에 할인 관측이 없으면 β 추정 불가로 표시된다.

사용자가 실제 **현재 재고·남은 유통기한·정가**를 입력하면 `/api/upload/discount`가 `model/dynamic_discount_pipeline.py`를 실행한다. 이 함수는 미래 기본 수요 배열, β 테이블, 재고·가격을 `model/model_b_sdp.py`에 전달한다. 수요 반응은 `exp(final_beta × [-log(1-discount_rate)])`이고 신선도 지수 2.0은 별도 가정이다. 응답은 할인율, 할인율별 기대 이익, 정가 유지 대비 차이, β와 출처, 기본 수요, 모의 품절 위험을 포함한다. 과거 실제 판매나 미래 실제 판매를 미래 예측의 특징으로 넣지 않는다.

입력 컬럼은 `ColumnMapping` 또는 자동 별칭 매핑으로 `date`, `product_id`, `store_id`, `quantity`, `commodity`, `sub_commodity`, `discount_rate`에 맞춘다. `SALES_VALUE`와 `RETAIL_DISC`가 있다면 `-RETAIL_DISC / (SALES_VALUE - RETAIL_DISC)`로 할인율을 계산하고 0~0.9로 제한한다. 반품의 음수 판매량은 0으로 처리한다. `CHEESES`는 `CHEESE`로 통합한다.

## Colab 예시

프로젝트를 Colab 작업 폴더에 복사하고 다음을 실행한다.

```python
!pip install -r requirements.txt
import sys
sys.path.insert(0, "model")
import pandas as pd
from dynamic_discount_pipeline import run_dynamic_discount_pipeline

history = pd.read_csv("history.csv")
future = pd.read_csv("forecast_q_base.csv")
inventory = pd.read_csv("current_inventory.csv")
metadata = pd.read_csv("product_metadata.csv")
result = run_dynamic_discount_pipeline(history, future, inventory, metadata)
display(result)
```

`future`에는 `date, store_id, product_id, q_base`, `inventory`에는 `store_id, product_id, current_inventory, remaining_shelf_life, price`, `metadata`에는 `product_id, commodity, sub_commodity, shelf_life_days`가 필요하다. `history`에는 예측 시점 **이전**의 관측만 넣는다. 현재 로컬 업로드 상태는 사용자별 계정 저장소가 아니므로 실제 다중 매장 운영 전에 인증과 데이터 분리가 필요하다.
