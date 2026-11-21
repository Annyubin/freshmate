# 사용자별 LightGBM 학습과 배포

업로드 실행 시 기존 `claudebuild.make_features`로 사용자 판매 이력의 학습 행을 만들고, 기존 과거 캐시와 합쳐 h=1~7 LightGBM 모델을 각각 학습합니다. 사용자 학습 행에는 가중치 20을 적용합니다. 이 값은 초기 시제품 설정이며 검증 데이터로 조정해야 합니다. 예측용 모델과 별도로, 할인 실험에 필요한 최근 오차는 기존 과거 캐시만으로 학습한 기준 모델에서 계산합니다.

모델 파일은 Git 저장소에 넣지 않습니다. 로컬에서는 `data/runs/<upload-id>/models/lightgbm_h1.txt`부터 `h7.txt`까지 저장합니다. Docker 배포에서는 업로드가 끝나면 Supabase의 비공개 `freshmate-data/<user-id>/models/<upload-id>/`에 저장합니다. 기존 사용자별 Storage 정책이 다른 계정의 모델 읽기를 막습니다. 업로드 원본과 최근 결과도 기존 방식대로 사용자별로 분리합니다.

현재 API는 매 업로드마다 학습한 뒤 즉시 추론합니다. 저장된 모델을 선택해 다시 추론하는 API, 모델 삭제·버전 관리 UI, 사용자 정의 모델 업로드는 다음 단계입니다. 모델 종류를 늘릴 때에는 특징 생성, 학습, 직렬화, 추론을 별도 모듈 인터페이스로 분리하고, 모델 메타데이터에 사용자 ID·업로드 ID·학습 자료 범위·모델 종류·특징 버전을 기록해야 합니다.

## 서버 배포

프로젝트의 `Dockerfile`은 Python 런타임에 `lightgbm`, `libgomp1`, 학습 코드와 과거 특징 캐시를 포함합니다. Render Web Service가 이 Dockerfile을 빌드하면 업로드 요청에서 서버 측 학습이 실행됩니다. `VITE_SUPABASE_URL`과 `VITE_SUPABASE_PUBLISHABLE_KEY`는 빌드 인자로도 전달돼야 하며, 같은 값을 런타임 환경 변수에도 설정해야 인증과 모델 저장이 작동합니다. `UPSTAGE_API_KEY`는 챗봇 사용 시에만 필요합니다. Supabase SQL Editor에서 `deploy/supabase-storage.sql`을 적용해야 합니다.

배포 후 로그인 → 40일 이상 판매 이력 업로드 → 매핑 확인 → 분석 실행 → 결과의 7일 예측 확인 → Supabase Storage에서 해당 계정의 `models/<upload-id>/lightgbm_h1.txt`~`h7.txt` 확인 순서로 검증합니다. 35~36일 이력에서는 뒤쪽 예측 기간의 사용자 학습 행이 부족할 수 있으므로 결과 경고를 확인해야 합니다. 여러 사용자의 무거운 학습을 동시에 처리할 운영 환경에는 별도 작업 큐와 학습 워커가 필요합니다.
