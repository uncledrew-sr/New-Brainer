# 시스템 구조

반응형 Next.js·TypeScript 웹 → FastAPI → Google ADK / Gemini → 허용된 출처 어댑터와 PostgreSQL(Cloud SQL)의 순서로 연결한다. Cloud Run이 웹·API의 배포 대상이다. 자격 증명은 서버 측에서만 사용한다.

1. 웹이 인증된 세션으로 실행을 요청한다. FastAPI가 소유자, 입력, 허용 출처를 검증하고 실행 키를 등록한다.
2. 초기 구현안은 제한 시간 내 동기 실행이다. API가 같은 프로세스에서 Orchestrator를 호출한다. 각 도구 호출과 판단은 run_id로 기록한다. 응답 이후 인스턴스 내부의 백그라운드 작업에 의존하지 않는다.
3. Curator의 저장과 저장 판정은 같은 트랜잭션으로 확정한다. 브리핑은 해당 날짜에 확정된 공개 가능 결과와 출처를 읽는다. 중간 실패 시 확보된 근거와 완료한 작업을 구분한다.
4. 결과를 반환하면 웹이 실행 상세·기억을 다시 읽는다. 연결이 끊기면 같은 실행 키로 기존 상태를 확인한다. 비정상 종료된 실행은 만료 시 실패로 정리하며 완료된 저장을 중복 반영하지 않는다.

## 배포 아키텍처 및 CI/CD

Google Cloud Run과 Cloud SQL for PostgreSQL을 운영 인프라로 사용하며, Google Cloud Build를 통해 컨테이너 이미지를 빌드하고 Artifact Registry에 보관한다.

1. **데이터베이스 및 보안 인프라**:
   - 데이터베이스: Google Cloud SQL for PostgreSQL 16 (`new-brainer-db`, Enterprise Edition, `db-f1-micro`, SSD 10GB, Single Zone).
   - 접속 방식: Cloud Run의 내장 기능인 Cloud SQL Auth Proxy (`--add-cloudsql-instances=iceu-702:asia-northeast3:new-brainer-db`)를 통해 컨테이너 내부의 Unix Domain Socket(`/cloudsql/...`)으로 통신하며, 공용 네트워크에 포트를 노출하지 않는다.
   - 인증 정보 관리: 데이터베이스 연결 URL(`new-brainer-db-url`), `gemini-api-key`, `scheduler-token`, 외부 API 키(`data-go-kr-api-key`, `dart-api-key`, `finnhub-api-key`) 6종을 모두 GCP Secret Manager에 보관하고 Cloud Run `--set-secrets`로 안전하게 마운트한다.
   - IAM 최소 권한: Cloud Run 서비스 계정에 `roles/cloudsql.client` 및 `roles/secretmanager.secretAccessor` 권한을 부여하여 안전하게 격리한다.

2. **빌드 파이프라인**:
   - 백엔드: `deploy/cloudbuild.backend.yaml` 설정을 사용하여 프로젝트 루트 컨텍스트에서 `-f backend/Dockerfile`로 빌드.
   - 프런트엔드: `deploy/cloudbuild.frontend.yaml` 설정을 사용하여 `frontend/` 컨텍스트에서 Next.js Standalone 빌드.
   - 각 이미지는 Artifact Registry(`asia-northeast3-docker.pkg.dev/<PROJECT_ID>/new-brainer/`)에 버전 태그별로 푸시된다.

3. **서비스 배포 및 연동**:
   - 백엔드 Cloud Run 서비스를 먼저 배포하여 공개 URL을 획득하고 Cloud SQL 및 Secret Manager를 바인딩한다.
   - 프런트엔드 Cloud Run 서비스 배포 시 `API_URL`, `BACKEND_INTERNAL_URL` 및 `NEXT_PUBLIC_API_BASE_URL` 환경 변수로 백엔드 URL을 주입하여 API 프록시 및 세션 전달을 연결한다.
   - 컨테이너 시작 시 Alembic 마이그레이션(`alembic upgrade head`)이 자동 실행되어 Cloud SQL에 스키마를 최신 상태로 유지한다.


서버는 세션에서 사용자 ID를 얻고 모든 DB 읽기·쓰기에 소유자 조건을 적용한다. 출처 어댑터는 승인된 주소와 필드만 처리한다. 연결 비밀은 Secret Manager 등 서버 비밀 저장소에서 주입한다. Cloud Run 인스턴스 수와 DB 연결 풀을 함께 제한한다.

GCP Cloud Scheduler(`new-brainer-daily-briefing`, `0 * * * *`, `Asia/Seoul`)가 1시간 주기로 `POST /v1/internal/scheduler/briefing`을 `X-Scheduler-Token` 인증과 함께 호출한다. 서버는 매회 `scheduler-YYYY-MM-DD-HH-{owner}` 멱등 키로 중복을 차단하고, 비동기 백그라운드 실행으로 `RunEvent`를 실시간 기록한다.
