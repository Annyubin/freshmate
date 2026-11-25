# 팀원 전달 가이드 — FreshMate 분석 모듈

이 파일을 과업 담당 팀원에게 보내 주세요. 현재 웹 프로젝트는 **Python 함수로 모듈을 연결**합니다. 가격탄력성·초기재고 팀원은 별도 HTTP API를 만들 필요가 없습니다. 다른 언어 또는 별도 서버가 꼭 필요하다면 아래 함수와 같은 입출력을 제공하는 Python 호출 래퍼까지 같이 전달해 주세요.

현재 사례 화면은 dunnhumby 과거 분석입니다. 업로드 실험은 기존 과거 학습 캐시를 이용하며, **사장님별 모델 학습·저장은 아직 구현되지 않았습니다.** 아래의 수요예측 모델 저장 규약은 다음 단계 설계안이고 현재 호출되는 API가 아닙니다.

## 1. 공통으로 받는 자료

업로드 화면에서 사용자가 컬럼 매핑과 판매값 단위를 확인하면 `scripts/new_data_pipeline.py`가 품목별 일별 `pandas.DataFrame`을 만듭니다. 팀원 모듈은 이 DataFrame 하나와 해당 품목의 예측 요약 딕셔너리를 받습니다.

```python
# history: 매장 A의 품목 B, 날짜순 일별 DataFrame
history.columns
# store, item, date, quantity, price, discount, traffic, path, commodity,
# day_observed, price_observed, discount_observed

# forecast: 같은 품목의 예측 요약 (현재 예시)
forecast = {
    "dataset": "scm_project",
    "item": "A / B",      # 현재 결합 키: "매장 / 품목"
    "category": "PRODUCE",
    "q_base": 12.4,       # 다음 날 예측 판매 개수
    "q_h1": 12.4, "q_h2": 11.8, "q_h3": 11.3,
    "q_h4": 10.9, "q_h5": 10.6, "q_h6": 10.2, "q_h7": 9.9,
    "sigma_e": 3.2,       # 최근 28일 예측 오차의 표준편차, 개수 단위
}
```

`date`는 pandas 날짜, `quantity`는 판매 **개수**, `discount`는 0~1 할인율입니다. `price`, `discount`, `traffic`는 원본에 없으면 결측일 수 있습니다. `day_observed`, `price_observed`, `discount_observed`는 해당 날짜/값이 실제 업로드 파일에 있었는지 나타냅니다. 비어 있던 날짜는 사용자 확인 후 판매 0으로 채울 수 있고 가격·할인 값은 연속화를 위해 앞/뒤 값으로 채워질 수 있으므로, **가격탄력성 추정에서는 관측 여부 플래그를 확인해야 합니다.** 현재 업로드 실험은 최소 35일, 판매량 상위 최대 5개 매장·품목 시계열을 처리합니다.

`forecast`의 `q_base`와 `sigma_e`가 유효해도 실제 매장 재고·원가·유통기한을 의미하지 않습니다. 필요한 원천 컬럼이 없으면 추정값을 만들어내지 말고 `{}`를 반환해 현재 가정으로 돌아가게 해 주세요.

## 2. 가격탄력성 담당 팀원에게

수정할 파일: `model/stages/elasticity.py`의 **`estimate_from_history` 함수 본문**. 함수 이름과 두 인수는 유지해 주세요.

```python
def estimate_from_history(history, forecast) -> dict[str, float]:
    # 관측된 가격/할인·판매량의 변화를 검증해 추정
    # 추정 불가: return {}
    return {
        "policy_elasticity": 1.8,
        "policy_elasticity_conservative": 1.2,  # 선택, primary보다 작아야 함
    }
```

두 값은 유한한 양수입니다. `policy_elasticity_conservative`만 단독으로 내보내면 오류가 납니다. 기본값은 각각 1.5와 1.0입니다. 이 값은 **SDP 정책 설계**에 반영됩니다. 현재 정책 평가의 실제 탄력성 1.0·1.5·3.0 시나리오는 별도 가정이므로, 팀원 추정값만으로 평가 시나리오가 바뀐다고 설명하면 안 됩니다.

가격/할인 변동이 없거나 가격과 수요 변화의 식별이 불가능한 경우, 프로모션·계절성 등의 교란을 다루지 못한 경우의 처리 기준을 README에 적어 주세요. 원본 업로드 행이 필요한 기법이라면 이 일별 계약만으로 충분하다고 가정하지 말고 필요한 원본 컬럼과 전달 방식을 먼저 제안해 주세요.

팀원 예정 방식은 **표본이 충분하면 subcommodity별 추정, 신뢰도가 낮으면 commodity별 추정**입니다. 지금 함수는 선택된 한 품목의 `history`만 받으므로 commodity 대체 추정에 필요한 다른 품목 이력을 아직 전달하지 않습니다. 팀원은 최소 표본수·신뢰도 기준과 대체값의 출처(`subcommodity` 또는 `commodity`)를 함께 정의해 주세요. 통합 시 업로드의 상위 5개 제한을 넘어 같은 commodity의 학습 이력을 전달하도록 입력 계약을 확장해야 합니다. 현재 코드가 이 대체 추정을 한다고 간주하면 안 됩니다.

## 3. 초기재고 담당 팀원에게

수정할 파일: `model/stages/initial_inventory.py`의 **`estimate_from_history` 함수 본문**. 함수 이름과 두 인수는 유지해 주세요.

```python
def estimate_from_history(history, forecast) -> dict[str, int]:
    # 실제 재고/발주 제약이 없어서 추정 불가하면 return {}
    return {"initial_stock": 58}  # 양의 정수, 개수 단위
```

현재 대체 공식은 매핑된 품목별 유통기한 동안의 h=1~7 일별 예상 수요에 안전계수 1.65 × 예측 오차를 더합니다. 8일째 이후는 h=7 예측을 반복합니다. 유통기한은 `category_shelf_life_v5.xlsx`의 `유통기한(일)`을 SUB_COMMODITY 이름으로 찾고, 같은 이름에 값이 여러 개면 가장 짧은 값을 사용합니다. 이름이 없거나 값이 모두 비면 수요예측만 하고 할인 실험에서 제외합니다. 소수 일수는 하루 단위 SDP를 위해 내림합니다. 품목별 실측 유통기한이나 실제 보유 재고가 있으면 어떤 컬럼이 필요한지 먼저 알려 주세요. 현재 업로드 실험은 시작 재고가 1,000개를 넘는 품목의 할인을 생략하며 팀원 모듈의 결과를 받은 **뒤에** 이 한도를 검사합니다.

팀원이 다음 버전에서 **안전재고 항을 제외한 초기재고 계산**을 제공할 예정입니다. 이 함수가 양의 정수 `initial_stock`을 반환하면 현재의 1.65 공식 대신 그 값이 쓰입니다. 계산에 필요한 실제 재고·발주량·리드타임 등의 입력과, 결과가 이미 보유한 재고인지 새로 입고할 양인지 정의해서 전달해 주세요. 현재 기본 공식 자체는 아직 바꾸지 않았습니다.

## 4. 전달할 파일과 검증 기준

각 팀원은 다음을 한 묶음으로 전달해 주세요.

- 수정한 Python 파일과 추가 의존 패키지 목록 (`requirements.txt`에 반영할 버전 포함)
- 알고리즘 설명: 사용 컬럼, 학습/추정 기간, 결측·이상치 처리, 추정 실패 시 `{}` 반환 조건
- 작은 익명 예시 데이터와 기대 결과, 입력을 바꿨을 때 결과가 바뀌는 검증 코드
- 추정값의 단위·허용 범위·출처, 적용하면 안 되는 데이터 조건

연결 확인은 프로젝트 루트에서 `python -m compileall -q model/stages scripts/new_data_pipeline.py`와 `npm run build`를 실행합니다. 이어 익명 예시로 업로드 분석을 수행하고 `data/runs/<실행ID>/forecast_params.csv`의 선택 열에 **추정값이 채워졌는지** 확인합니다. 같은 실행의 `comparison.csv`에는 실제 사용한 `initial_stock`, `policy_elasticity`, `inventory_source`, `elasticity_source`가 기록됩니다. 값이 없는 입력에서도 기존 가정으로 정상 실행돼야 합니다.

함수의 반환 형식은 `model/stages/prepare_parameters.py`가 검사하고, 숫자 범위는 `model/stages/elasticity.py`, `model/stages/initial_inventory.py`와 시뮬레이터가 검사합니다. 다른 이름의 필드를 반환하면 분석이 실패하므로 필드 추가가 필요하면 먼저 이 계약을 함께 수정해 주세요.

## 5. 수요예측·사장님별 모델 담당 팀원에게 (다음 단계 제안)

현재 `scripts/new_data_pipeline.py`는 업로드 시에도 **기존 사례 특징 캐시로 LightGBM을 적합**합니다. 사장님별 모델을 만들려면 이 학습 부분을 별도 단계로 교체해야 합니다. 아직 해당 함수·회원 API는 연결되어 있지 않습니다. 구현 전에는 다음 입출력을 합의해 주세요.

```python
def train_owner_model(owner_id: str, daily_history, artifact_dir) -> dict:
    """서버가 인증한 owner_id의 이력만 사용해 학습·시간순 평가하고 모델을 저장."""
    return {
        "model_version": "...",
        "horizons": [1, 2, 3, 4, 5, 6, 7],
        "feature_columns": ["..."],
        "train_period": {"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"},
        "metrics": {"...": "..."},
        "artifact_paths": {"h1": "..."},
    }
```

학습 특징은 친구의 `claudebuild.make_features`와 일치해야 하며, 사용자별 이력만 학습에 사용하고 시간순 검증으로 누수를 점검해야 합니다. 모델 파일 외에 컬럼 매핑·판매 단위·특징 버전·학습 기간·평가 지표를 함께 저장해야 다음 업로드에서도 같은 모델을 안전하게 사용할 수 있습니다. `owner_id`는 브라우저가 임의로 보낸 문자열이 아니라 **인증된 서버가 부여한 값**이어야 합니다. 지금의 로컬 API는 인증과 사용자별 저장소가 없으므로 이 함수만 추가해서 다중 사용자 서비스로 공개하면 안 됩니다.

## 6. 별도 HTTP API가 필요한 경우

현재 연결은 Python 함수이므로 API 서버가 필요하지 않습니다. 별도 서비스로 제공해야 한다면 먼저 위 함수의 Python 래퍼를 같이 제공하고, 그 래퍼가 서비스의 요청·응답을 이 계약으로 변환하도록 해 주세요. HTTP 경로·인증·타임아웃·버전·오류 형식은 통합 전에 합의해야 합니다. **현재 FreshMate에는 팀원 추정용 HTTP 엔드포인트가 없습니다.** Upstage API는 업로드 컬럼 매핑과 챗봇에만 사용합니다.
