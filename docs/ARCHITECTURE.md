# 시스템 아키텍처 (ARCHITECTURE)

## 전체 실행 경로

`Next.js(TypeScript)` -> `Next.js API Proxy(/api/[...path])` -> `FastAPI` -> `Google ADK / Gemini` -> `공식 출처 어댑터 & PostgreSQL(Cloud SQL)` 구조로 동작한다.

1. **인증 및 세션**: 사용자가 Google OAuth로 로그인하면 `POST /v1/auth/google`이 ID Token을 검증해 세션 쿠키/토큰을 발급한다. 프런트엔드 프록시는 인증 세션(또는 개발 환경의 `demo-user`)을 백엔드로 전달한다.
2. **비동기 실행 및 실시간 폴링**: `POST /v1/runs` 및 `POST /v1/briefings/run`은 실행 레코드를 생성한 뒤 즉시 `state: "running"`을 반환하고 백그라운드 스레드에서 에이전트 파이프라인을 실행한다. 프런트엔드는 500ms 간격으로 `GET /v1/runs/{id}`를 폴링해 `RunEvent`를 실시간 표시한다.
3. **도메인 병렬 조회 및 저장**: 백그라운드 스레드는 활성화된 도메인·출처 어댑터를 병렬로 호출하고, 분석 결과와 Curator 저장 판정을 단일 트랜잭션으로 커밋한다.

## Google Cloud 프로덕션 인프라

- **Cloud Run (`new-brainer-backend`, `new-brainer-frontend`)**:
  - 백엔드 서비스는 HTTP 응답 이후에도 백그라운드 에이전트 스레드가 중단되지 않도록 `--no-cpu-throttling` 옵션을 사용한다.
  - 컨테이너 시작 시 `alembic upgrade head`를 자동 실행해 스키마를 최신 상태로 유지한다.
- **Cloud SQL (`new-brainer-db`)**:
  - `--add-cloudsql-instances`로 연결된 Unix Domain Socket을 통해 비공개 통신한다.
- **GCP Secret Manager (7종)**:
  - `new-brainer-db-url`, `gemini-api-key`, `scheduler-token`, `data-go-kr-api-key`, `dart-api-key`, `finnhub-api-key`, `google-client-id`를 `--set-secrets`로 마운트한다.
- **Cloud Scheduler (`new-brainer-daily-briefing`)**:
  - `0 * * * *` (`Asia/Seoul`) 주기로 `POST /v1/internal/scheduler/briefing`을 `X-Scheduler-Token` 인증과 함께 호출해 브리핑을 자동 갱신한다.
- **Cloud Build & Artifact Registry**:
  - `deploy/deploy.sh`가 `deploy/cloudbuild.backend.yaml`, `deploy/cloudbuild.frontend.yaml`로 이미지를 빌드해 `asia-northeast3-docker.pkg.dev/iceu-702/new-brainer/`에 푸시하고 순차 배포한다.
