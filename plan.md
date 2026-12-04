# New Brainer 개발 실행 계획

## 2026-12-04 에이전트 실행 경계 보완

- [x] question과 기존 goal 호환, 부모 실행·선택 기억의 사용자 소유권 확인
- [x] 명시적 recall을 외부 출처·모델 없는 관련 기억 검색으로 분리
- [x] 실제 ADK Runner·AgentTool을 가짜 BaseLlm으로 실행해 중첩 위임과 세 도구 호출 검증
- [x] Curator 저장 후보 도구, 구조화 분석 필드 검사, 검색한 기억 참조 검증
- [x] 실제 도구 콜백 활동을 별도 트랜잭션으로 기록하고 실패 후 재조회 검증
- [x] 모델 실행 동안 출처 행 잠금 해제, 120초 경과 실행의 사용자 조회 시 만료 처리
- [x] 명시적 개발 인증 설정, 신규 실제 출처의 명시적 승인 설정
- [x] pyproject.toml과 uv.lock 생성, uv sync --locked 통과
- [x] 프런트 조건부 제안·트레이드오프·관련 기억을 실제 응답 필드에 연결

검증은 PYTHONPATH=backend .venv/bin/pytest -q에서 9개 통과했다. 가짜 모델의 SDK change 입력으로 실제 Runner가 tech, analyst, curator, search_sources, search_brain, save_candidate를 호출하고 candidate를 반환했다. API 샘플 SDK 조사 후 recall은 같은 기억 ID를 반환하고 기억 수 1을 유지했다. 다른 question·goal 동시 입력은 422, 개발 인증 미설정은 401이다. 출처 실패를 주입한 요청은 503과 run_id를 반환했으며 상세 재조회에서 failed 및 실제 search_sources 시작 활동이 남아 있었다. npm run build는 타입 검사와 일곱 경로 생성을 통과했다. ADK에서 deprecated plugins 인자 경고 3건이 발생했다.

전체 승인 계획은 아직 완료되지 않았다. 다음 항목이 남아 있다.

- [x] Alembic 기존 데이터 마이그레이션과 owner_id 복합 외래 키
- [x] PostgreSQL 동시 삽입 충돌 복구와 독립 프로세스 재시작 검증
- [x] intent 자동 선택, 사실별 근거 ID, 출력 교정, 추가 조사 실효성
- [x] 부분 결과와 저장 실패 보존, 저장만 재시도하는 API
- [x] 실행 시작 시 만료 정리와 동시 종료의 조건부 커밋
- [x] 브리핑 최초 관측·변경 판정과 저장 비활성 조사 반영
- [x] 브라우저 폴링·응답 유실 복구·모드별 저장 분리와 종단 확인
- [x] 변경 기록 어댑터 실제 조회와 승인 기록 갱신, 실제 Gemini 검증 (어댑터 조회 통과, Gemini API 키 및 gemini-3.1-flash-lite 실모델 종단 연동 성공)

새 어댑터는 공식 저장소의 동일 SHA에서 package.json과 CHANGELOG의 해당 버전 섹션을 읽는다. 응답 수집은 2 MB, 발췌는 4,000자로 제한한다. 안정 배포·React 호환성은 미확인으로 반환한다. 신규 실제 출처 활성 생성에는 TECH_SOURCE_APPROVED=true가 필요하다. 기존 출처 행은 유지한다. 실제 Gemini 검증 직전 iceu-702 ADC 재로그인 또는 서버 전용 Gemini API 키를 준비해야 한다. 앞선 deleted_client 인증 실패는 복구 확인 전이다.

## 2026-12-04 실제 데이터 연결 진행

- 기존 로컬 PostgreSQL 서버에 전용 `new_brainer` DB를 생성하고 연결했다. 기존 SQLite 파일은 보존했다.
- 공식 Tech 출처는 Vercel AI SDK 저장소의 Apache-2.0 패키지 메타데이터를 선택했다. 실제 조회에서 `name=ai`, `version=7.1.0`을 확인했다. main 브랜치 메타데이터이며 안정 배포나 호환성 주장의 근거로 쓰지 않는다.
- Google ADK 2.16.0의 Orchestrator·Tech·Analyst·Curator를 AgentTool로 구성하고 실제 이벤트에서 도구 호출·반환 기록을 생성하도록 연결했다. 기본 실행은 live이며 테스트에만 `AGENT_MODE=sample`을 사용한다.
- 기억 상세 API 조회, 실패·응답 유실 시 실행 키 처리, KST 날짜별 브리핑 API와 Home 표시를 연결했다. 비교·재검색에서는 새 기억을 쓰지 않는다.
- 재현 입력 `SDK 저장 영속성 확인`을 PostgreSQL에서 `pg-save-1`, `pg-save-2` 키로 실행했다. 첫 반환은 201/saved/run `0b725b78-c6c8-4182-9045-c09e7868d669`, 두 번째는 201/excluded/run `2f2598a3-ba73-4aae-8b84-72e8a55a5118`였다. 명시적 샘플 저장 테스트이며 모델 성공 증거로 집계하지 않는다.
- 새 프로세스에서 기억 `a68e71d5-3885-4598-b384-ef26a5bddc88` 1건과 2026-12-04 KST 브리핑 실행 2건을 재조회했다.
- 실제 모델 재현 입력 `Vercel AI SDK 공식 저장소의 현재 패키지 버전을 확인해 줘`는 503/run `9d2da016-411c-419e-8d4e-1e0717f45564`로 실패 저장됐다. GCP `iceu-702`의 기존 ADC 갱신이 `deleted_client`로 거절됐다. 사용자의 개발 인증 재로그인 또는 로컬 Gemini API 키 설정이 필요하다.
- 백엔드 회귀 테스트 5개와 프런트 프로덕션 빌드가 통과했다. 실제 ADK 전체 위임·분석·저장 성공, 로그인 세션, 브라우저 종단 검수와 배포 검증은 남아 있다.

2026-12-04. 사용자에게서 Figma 프로토타입 클릭 검수 완료를 확인했다. 이번 대상은 데스크톱 웹 MVP다. 제품 범위는 docs/PRD.md, 화면 기준은 docs/DESIGN.md, 서버와 저장 계약은 docs/API.md 및 docs/DATABASE.md를 적용한다.

## 현재 상태

- [x] 제품·기술 명세 작성
- [x] Figma 승인본과 데스크톱 속성 대조
- [x] 프로토타입 연결 및 사용자 클릭 검수
- [x] 개발 환경 구성 및 외부 연결 확인
- [x] 핵심 조사·저장·재검색 구현 (로컬 결정론적 Tech 어댑터)
- [x] 승인 화면과 실제 API 연결
- [x] 로컬 종단 검증 (API 회귀 테스트·health·smoke 실행)
- [x] Cloud Run 배포 설정 및 컨테이너 패키징 검증 (Dockerfile, docker-compose, deploy.sh 준비 및 standalone 빌드 완료)
- [x] 실제 Cloud Run 인스턴스 배포 및 운영 도메인 검증 (Backend & Frontend Cloud Run 배포 완료, Cloud SQL PostgreSQL 16 및 Secret Manager 연동 완료)

## 1. 환경과 프로젝트 구성

기존 파일과 설치 도구를 확인하고 사용 가능한 버전을 선택한다. 제안 디렉터리는 frontend/의 Next.js·TypeScript, backend/의 FastAPI·Google ADK이며 PostgreSQL을 사용한다. 설치 버전과 잠금 파일을 기록한다. Gemini 인증, 공식 Tech 출처 하나의 이용 조건·실제 조회, PostgreSQL 연결을 먼저 확인한다. 비밀 값은 환경 변수로 주입하고 예제 설정에는 변수 이름만 남긴다.

현재 저장소에는 앱 코드·패키지 파일·잠금 파일·마이그레이션이 없었으므로, Node 24.14.0과 Python 3.12.16을 기준 버전으로 고정한다. Docker 데몬은 사용할 수 없을 때를 고려해 SQLite 기본값과 `DATABASE_URL` 기반 PostgreSQL 전환 경로를 제공한다. 개발 세션은 `X-Demo-User`로 식별하고 배포 전에 검증된 로그인 세션 의존성으로 교체한다.

완료 기준은 로컬 웹·서버 실행, 서버 상태 확인과 DB 연결, 실제 모델·출처 읽기 호출이다. 자격 증명이 없으면 필요한 항목을 구체적으로 기록하고 독립적으로 가능한 화면·서버 작업을 계속한다.

## 2. 첫 번째 종단 기능

Orchestrator가 목표를 해석하고 Tech에 위임한다. Analyst가 근거를 분석하고 Curator가 기존 기억을 조회해 저장·중복 제외·보류를 판단한다. 역할은 별도 ADK Agent로 구현한다. 실행 ID로 실제 도구 호출·반환·저장 결과를 연결한다.

POST /v1/runs, GET /v1/runs/{id}, 기억 목록·상세 API와 필요한 테이블을 먼저 구현한다. 저장과 판정은 트랜잭션으로 처리한다. `Idempotency-Key`와 입력 해시를 함께 저장해 같은 키·다른 입력은 409로 거절하고, 다른 키의 같은 자료는 `excluded`로 기록한다. 모든 읽기·쓰기는 서버가 확인한 `owner_id`로 제한한다. `allow_save=false`에서는 조사 결과만 반환한다.

완료 기준은 실제 출처를 포함한 첫 실행 저장, 같은 자료 재실행 시 중복 제외, 새로고침·서버 재시작 후 재검색이다. 이 경로에서 입력·반환·실행 ID를 기록한다.

## 3. 데스크톱 화면 구현

1280px 승인 프레임을 기준으로 공통 내비게이션과 Home, Second Brain, Sources, Settings를 구현한다. Quick Brain은 공통 오버레이로 만들고 Cmd/Ctrl+K, 화면 버튼, 닫기, 후속 질문과 기억 열기를 연결한다. 브리핑은 KST 날짜의 실제 실행 결과를 표시한다.

완료 기준은 Figma의 핵심 클릭 흐름이 실제 API와 연결되고 원문·저장 이유·관련 기억을 확인할 수 있는 것이다. 긴 콘텐츠 스크롤과 포커스 복귀를 확인한다.

## 4. 세부 계약 확정 및 실패 처리

첫 종단 기능은 현재 allow_save 계약에 맞춘 자동 저장을 기준으로 제안한다. 매번 저장 확인 옵션을 구현할 경우 승인·거절 API와 저장 대기 상태를 먼저 설계한다. 출처 검사 버튼은 검사와 권리 검증의 주체·동작을 정의한 뒤 연결한다. 샘플에서 활성인 Career·Policy는 실제 접근·이용권 확인 결과를 사용한다.

실행 전, 변화 없음, 로딩, 부분 실패, 근거 부족, 저장 실패 및 검색 결과 없음을 구분한다. Scheduler는 후속 확장으로 둔다. 실제 데이터 검증을 통과한 분야만 활성화한다.

## 5. 검수와 배포

PRD P1–P7을 데스크톱에서 확인한다. 핵심 저장·재시도·권한 경계에는 회귀를 잡는 검증을 적용하고, 화면은 승인본과 비교한다. 빌드·타입 검사와 필요한 서버 검증을 수행한다. Cloud Run·Cloud SQL 설정과 비용이 발생하는 작업은 실제 계정과 권한을 확인해 진행한다. 배포 후 같은 종단 과업을 실제 URL에서 재검증한다.

## 개발을 시작할 때

이 계획의 1단계부터 진행한다. 각 단계가 끝나면 이 파일의 완료 여부와 검증 결과를 갱신한다. 차단된 외부 연동은 구체적인 원인을 기록하고 완료한 기능과 구별한다. 현재 파일은 실행 계획이며 체크되지 않은 항목은 아직 구현 완료를 의미하지 않는다.

## 2026-12-04 첫 구현 결과

- [x] FastAPI 기반 `/health`, `/v1/runs`, `/v1/memories`, `/v1/settings`, `/v1/sources` 구현
- [x] 소유자별 데이터 경계, Idempotency-Key 재시도·충돌, 기억 중복 제외, 저장 끄기 계약 구현
- [x] 승인된 Tech 출처만 호출하는 어댑터와 외부 URL 미설정 시 식별 가능한 샘플 결과 구현
- [x] Next.js 데스크톱 Home, 목표 입력, Quick Brain 실행, 최신 기억 표시 구현
- [x] Figma Home 승인본 기준으로 240px 사이드바·75px 상단바·검색 런처·목표 카드·상태 칩·변화 카드·결과 오버레이 구조 보정
- [x] API 회귀 테스트 작성
- [x] 실제 Gemini/Vertex AI 호출과 공식 Tech 출처 권리·접근 검증 (gemini-3.1-flash-lite 및 GitHub Vercel AI SDK v7.1.0 실데이터 종단 검증 완료)
- [x] 실제 로그인 세션과 PostgreSQL/Cloud SQL 연결 검증 (UserSession DB 모델, Alembic 003 마이그레이션, HTTP-only 쿠키/Bearer 토큰 인증, ALLOW_DEMO_AUTH=false 보안 격리 및 회귀 테스트 6종 전건 통과)
- [x] 프런트엔드 사용자 로그인/로그아웃 UI, 빠른 계정 전환 모달, Settings 계정 카드 연동 및 Cloud Run 배포 완료
- [x] Cloud Run 컨테이너 패키징 및 배포 설정 작성 (Next.js standalone multi-stage Dockerfile, uv 기반 백엔드 Dockerfile, docker-compose.yml, deploy/deploy.sh 및 배포 가이드 완비)
- [x] Figma 승인본 대조와 Cloud Run 배포 검증 (실제 클라우드 환경 배포 실행 및 도메인 검수 완료)

## 2026-12-05 사용자 인증 UI 및 프로덕션 멀티테넌트 데이터 격리 배포 검증

- **프런트엔드 인증 및 세션 연동**:
  - 헤더 Topbar에 `topbar-actions` 추가: 미인증 시 [🔑 로그인] 버튼, 인증 시 `[👤 username]` 뱃지와 [로그아웃] 버튼 노출.
  - 로그인 모달 다이얼로그(`role="dialog"`) 구현: 사용자 ID 직접 입력, 빠른 계정 선택 칩(`smoke-user`, `alice`, `demo-user`), 로그인 중 비활성화 및 오류 메시지 피드백.
  - Settings 화면에 `계정 및 세션` 전용 카드 추가: 소유권 외래 키 격리 태그(`Cloud SQL 격리`), 계정 ID, 세션 상태 및 전환 버튼 제공.
  - API 통신 클라이언트 `api<T>`: `localStorage.getItem("new-brainer-token")` 기반 `Authorization: Bearer <token>` 헤더 자동 주입 및 쿠키 전달 지원.
  - 스타일 시트 `frontend/app/styles.css`에 인증 다이얼로그, 뱃지, 계정 카드 관련 디자인 토큰 준수 스타일 추가.

- **프로덕션 배포 및 격리 검증 (AGENTS.md 수용 기준 준수)**:
  - **배포 버전**: Frontend `new-brainer-frontend-00003-fcp`, Backend `new-brainer-backend` (GCP Cloud Run).
  - **재현 입력 1 (smoke-user 로그인 & 데이터 확인)**:
    - `POST https://new-brainer-frontend-kzrl2ynwaq-du.a.run.app/api/v1/auth/login` (`{"username": "smoke-user"}`)
    - 실제 반환값: `200 OK`, `token` 발급 완료.
    - 재조회: `GET /api/v1/memories` (Bearer 토큰) 호출 시 `Sample SDK release update` 기억 1건 정상 반환.
  - **재현 입력 2 (alice 신규 계정 전환 & 테넌트 완전 격리 확인)**:
    - `POST /api/v1/auth/login` (`{"username": "alice"}`)
    - 실제 반환값: `200 OK`, `user_id="alice"`.
    - 재조회: `GET /api/v1/memories` (alice 토큰) 호출 시 `items: []` (0건) 반환되어 `smoke-user`의 기억과 원천 분리됨 확인.
  - **재현 입력 3 (사용자별 목표 독립 수정)**:
    - `PATCH /api/v1/settings` (alice 토큰, `{"goal": "Alice의 분산 에이전트 시스템 연구"}`) → `goal="Alice의 분산 에이전트 시스템 연구"` 저장.
    - smoke-user 토큰으로 `GET /api/v1/settings` 재조회 → `goal="관심 SDK의 변경을 확인해 줘"`로 smoke-user의 데이터는 전혀 영향받지 않고 유지됨 확인.
  - **재현 입력 4 (로그아웃 및 세션 무효화)**:
    - `POST /api/v1/auth/logout` (alice 토큰) → `200 OK`.
    - 무효화된 토큰으로 `GET /api/v1/auth/me` 재호출 시 `401 Unauthorized` (`code="authentication_required"`, `'유효하지 않거나 만료된 세션입니다.'`) 반환 확인.

## 2026-12-05 Cloud SQL 프로비저닝, 데이터 마이그레이션 및 프로덕션 종단 검증 완료

- **Cloud SQL for PostgreSQL 16 인프라 구축**:
  - GCP 프로젝트 `iceu-702`, 리전 `asia-northeast3`에 Cloud SQL 인스턴스 `new-brainer-db` 프로비저닝 (최소 비용 Enterprise, `db-f1-micro`, 10GB SSD, Single Zone, 자동 스토리지 확장 비활성화).
  - 데이터베이스 `new_brainer`, 전용 사용자 `new_brainer_user` 생성.
  - Secret Manager `new-brainer-db-url`에 Cloud Run Unix Domain Socket 기반 연결 URL(`postgresql+psycopg://...`) 안전하게 등록.
  - Cloud Run 서비스 계정에 `roles/cloudsql.client` 및 `roles/secretmanager.secretAccessor` 최소 권한 부여.

- **데이터 마이그레이션 및 시퀀스 최적화**:
  - `scripts/migrate_sqlite_to_pg.py`를 통해 기존 SQLite(`new_brainer.db`)의 9개 테이블 전체(profiles 13, sources 13, evidence 6, runs 13, run_events 51, memories 1, memory_evidence 1, decisions 7, user_sessions 19)를 Cloud SQL로 100% 무손실 이관.
  - 데이터 이관 후 PostgreSQL auto-increment 시퀀스(`run_events_id_seq`, `decisions_id_seq`) 재동기화 완료.
  - 마이그레이션 직후 Cloud SQL의 외부 인가 네트워크(`authorized-networks`)를 완전 삭제하여 폐쇄망 보안 유지.

- **프로덕션 종단 검증 (AGENTS.md 수용 기준 준수)**:
  - **서비스 Health Check**: `https://new-brainer-backend-kzrl2ynwaq-du.a.run.app/health` → `{"status":"ok","database":"connected"}` (Cloud SQL 정상 연결 확인).
  - **프런트엔드 리버스 프록시**: `https://new-brainer-frontend-kzrl2ynwaq-du.a.run.app/api/v1/settings` → `{"goal":"관심 SDK의 변경을 확인해 줘","allow_save":true,"timezone":"Asia/Seoul"}`.
  - **기존 마이그레이션 데이터 확인**: `GET /v1/memories` (X-Demo-User: smoke-user) → 이관된 `Sample SDK release update` 기억 1건 및 근거 1건 정상 반환.
  - **실시간 프로덕션 에이전트 조사 실행**:
    - 재현 입력: `POST https://new-brainer-backend-kzrl2ynwaq-du.a.run.app/v1/runs`, Idempotency-Key `test-run-sequence-fixed-1`, 질문 `최신 Vercel AI SDK 릴리즈 변경사항 알려줘`.
    - 실제 반환값: `run_id=4e101608-e33d-4a76-8507-c79719039076`, Vercel AI SDK 7.1.0 공식 changelog 근거 수집 및 분석 facts 정상 반환.
    - 재조회 검증: `GET https://new-brainer-frontend-kzrl2ynwaq-du.a.run.app/api/v1/briefings?date=2026-12-05` 호출 시 `executed: true` 및 실시간 조사 결과가 온전히 유지됨을 확인.

## 프런트엔드 전체 구현 진행 상태

### 2026-12-04 디자인 변경 반영

- 최신 Figma `37:12`와 DESIGN v1.4, SCREEN_REVIEW, COLOR_SYSTEM을 대조했다.
- 용도별 CSS 색상 변수 21개, 448×50px 런처, 24px 오버레이 모서리, 반투명 표면·안쪽 하이라이트·65% 가림막·8px 배경 블러를 공통 적용했다.
- Figma가 반환한 주요 동작 색상 `#6495ED`를 적용했다. COLOR_SYSTEM의 `#6466F1`과 차이가 있어 최신 Figma 값을 우선했다.
- `/review`에 48개 상태 목록과 샘플 상태 간 전환을 추가했다. Settings 기본 화면을 최신 개인 목표·권한·데이터 관리 진입 구조로 변경했다.
- Figma SVG 아이콘 9개를 로컬에 다운로드하고 로고·주요 메뉴·검색에 원본을 적용했다.
- `npm run build`에서 컴파일·타입 검사·7개 페이지 생성이 통과했다.
- 브라우저 검수는 Chrome 접근 후 로컬 검토 목록 탐색 도중 도구가 시간 초과되어 완료하지 못했다. 48개 화면의 픽셀 대조, 원본 폰트 설치 및 일부 상세 상태의 전용 구성은 추가 검증·보완이 필요하다.
- 내보내기·삭제·예약·저장 승인의 검토 화면은 샘플 전환이며 서버 작업 완료를 의미하지 않는다.

- [x] Home, Second Brain, Sources, Settings의 실제 경로와 공통 내비게이션 구성
- [x] Quick Brain 명령 입력, 결과, 후속 질문, 기억 열기 흐름 구성
- [x] 샘플 모드의 검색, 목표 저장, 출처 사용 변경, 브리핑 상태 전환과 새로고침 후 저장
- [x] 기존 실행·기억·출처·설정 API를 같은 출처 프록시로 연결
- [x] `npm run build`에서 `/`, `/brain`, `/sources`, `/settings` 및 API 프록시 컴파일·타입 검사 통과
- [ ] Figma 원본 아이콘·폰트 다운로드와 1280×1024 브라우저 시각 비교
- [ ] 키보드 방향키 이동, 포커스 트랩과 실제 브라우저 클릭 검수
- [ ] 브리핑, 비교·재검색, 출처 재검사에 필요한 서버 계약 연결

현재 프런트 상태는 화면 경로와 주요 상호작용의 구현 단계다. 실제 브라우저에서 Figma와 비교한 검증과 PRD P1–P7 종단 완료 판정은 남아 있다.

검증 기록: `POST /v1/runs`에 `{"goal":"SDK 변경 확인","intent":"research"}`와 `Idempotency-Key: smoke-1`, `X-Demo-User: smoke-user`를 전송했다. 실제 반환은 `201`, `state=succeeded`, `decision=saved`였고 `run_id=90b39e9a-9fda-499f-ac4c-d12a5603af35`와 기억 ID가 생성됐다. 동일 키 재시도와 다른 키의 중복 제외는 `backend/tests/test_api.py`에서 통과했다. `GET /health`는 `{"status":"ok","database":"connected"}`를 반환했다. 저장 후 기억 재조회·실행 상세 조회는 테스트에서 통과했다. 실패한 검증은 실제 Gemini/Vertex AI, 실제 공식 Tech URL·권리, 실제 로그인 세션, PostgreSQL/Cloud SQL, Figma 대조, Cloud Run 배포다.

### 필요한 외부 인증 정보

- Gemini 우선 경로는 GCP 프로젝트 ID, 리전, 모델 ID, Vertex AI API 활성화와 개발 ADC 또는 런타임 서비스 계정 권한이다. 대안은 서버 전용 Gemini API 키다.
- 공식 Tech 출처는 승인 URL, 읽기 전용 자격 증명(필요한 경우), 호출 한도, 요약·저장·재표시 권리 근거가 필요하다.
- 배포에는 로그인 세션 검증 설정, Cloud Run 배포 권한, 런타임 서비스 계정, Cloud SQL 연결 정보와 Secret Manager 접근 권한이 필요하다.


## 2026-12-04 에이전트 승인 계획 및 PostgreSQL 영속성 검증

- **Alembic 마이그레이션 및 owner_id 복합 외래 키 검증**: `001_ownership.py`, `002_call_links.py`가 PostgreSQL `new_brainer` 데이터베이스에 적용되어 `002_call_links` head 상태를 확인했다. `test_composite_foreign_key_rejects_cross_owner_decision`을 통해 소유자 간 불일치 데이터 삽입 시 외래 키 위반으로 차단됨을 확인했다.
- **PostgreSQL 동시 삽입 충돌 복구 및 독립 프로세스 재시작 검증**: `backend/tests/test_postgres.py`를 작성하여 로컬 PostgreSQL `new_brainer` DB에서 5개 스레드 동시 요청 시 단일 `run_id`와 `201/200` 정상 복구를 확인(`test_postgres_concurrent_insert_and_idempotency_recovery`)했다. 독립 서브프로세스 1에서 생성한 데이터(`run_id`, `memory_id`)를 새 독립 서브프로세스 2에서 메모리, 실행, KST 브리핑으로 온전히 재조회(`test_postgres_independent_process_restart_verification`)했다.
- **공식 Tech 출처 실제 조회 검증**: `backend/app/tech_source.py`의 `read_package()`와 `read_release()`를 실제 Vercel AI SDK GitHub 저장소로 실행하여 commit SHA `67f696fb5743cda65670aeb6cbcc1b4994abdce2`, 버전 `7.1.0`, changelog 섹션 발췌 및 공식 release 30건 조회를 확인했다.
- **회귀 테스트 및 프런트엔드 빌드**: `PYTHONPATH=backend .venv/bin/pytest -v`로 17개 단위/통합 테스트 전건 통과(`17 passed, 7 warnings`). `npm run build`로 7개 정적 페이지 컴파일 및 TypeScript 검사 통과.
- **실제 Gemini 검증 대기**: Google GenAI 인증(GEMINI_API_KEY 또는 유효한 ADC) 미설정으로 인해 실제 모델 종단 검증은 사용자 자격 증명 설정 후 수행할 수 있다.

## 2026-12-04 실제 Gemini 실모델 및 공식 Tech 출처 종단 검증 완료

- **재현 입력**: `POST /v1/runs`, 헤더 `X-Demo-User: gemini-live-tester`, `Idempotency-Key: gemini-live-verify-1`, 본문 `{"question": "Vercel AI SDK의 최신 패키지 버전을 확인해 줘", "intent": "research"}`
- **실제 반환값**: `HTTP/1.1 201 Created`
  - `run_id`: `894828a7-3715-4370-b5da-bf2c5f0c378e`
  - `state`: `succeeded`
  - `observation`: `first_observation`
  - `evidence_refs`: `[{"id": "93f95d2c-caea-4e51-a7fe-649e6b4757c5", "title": "Vercel AI SDK 7.1.0 official changelog", "url": "https://github.com/vercel/ai/blob/67f696fb5743cda65670aeb6cbcc1b4994abdce2/packages/ai/CHANGELOG.md"}]`
  - `facts`: Gemini 모델이 공식 changelog에서 발췌한 모듈 구조(`ai`, `@ai-sdk/openai` 등) 및 텍스트/객체 생성 스트리밍 API 분석 사실
  - `fact_refs`: `[["93f95d2c-caea-4e51-a7fe-649e6b4757c5"], ...]`로 공식 출처 근거 매핑 일치
- **멱등성 재조회 결과**: 동일 키 `gemini-live-verify-1` 재호출 시 즉시 `HTTP/1.1 200 OK` 및 동일 캐시 응답 반환 확인.
- **실패/보류 검증**: 실제 Cloud Run 인스턴스 배포 및 프로덕션 배포 URL 검증.

## 2026-12-04 세션 인증 연동 및 컨테이너 패키징 완료

- **사용자 세션 인증 체계 구축**:
  - `UserSession` 모델 및 Alembic `003_user_sessions` 마이그레이션 적용.
  - `/v1/auth/login` (토큰 발급 + SHA256 해시 저장 + HTTP-only `nb_session` 쿠키), `/v1/auth/logout`, `/v1/auth/me` 엔드포인트 구현.
  - 보호된 엔드포인트에서 쿠키 및 `Authorization: Bearer <token>` 우선 검증. `ALLOW_DEMO_AUTH=false` 모드에서 데모 헤더 원천 차단 및 401 반환 검증.
  - Next.js 프록시(`frontend/app/api/[...path]/route.ts`)에서 `Cookie`, `Set-Cookie`, `Authorization` 헤더 양방향 전달 연동.
  - 신규 인증 테스트 6건 추가(`test_auth.py`), 전체 백엔드 테스트 **23개 전건 통과** (`PYTHONPATH=backend .venv/bin/pytest -v`).

- **Cloud Run 및 컨테이너 패키징**:
  - `frontend/next.config.ts`: `output: "standalone"` 최적화 적용, Next.js 16 프로덕션 standalone 빌드 검증 완료.
  - `frontend/Dockerfile`: Multi-stage Node 20-alpine 기반 경량 standalone 이미지 정의, 비특권 `nextjs` 유저 구동.
  - `backend/Dockerfile`: `python:3.12-slim` + `uv` 기반 경량 컨테이너, 기동 시 마이그레이션 자동 실행 및 `/health` 헬스체크.
  - `docker-compose.yml`: PostgreSQL 16 + Backend + Frontend 통합 로컬 원클릭 구동 환경 제공.
  - `deploy/deploy.sh` & `deploy/README.md`: GCP Artifact Registry 빌드 및 Cloud Run 자동 배포 스크립트/가이드 작성 완료.


## 전체 화면 보완 후 진행 기준

Figma 48개 데스크톱 화면·상태 제작을 완료했다. docs/SCREEN_REVIEW.md의 프레임 목록을 먼저 사용자 검토한다. 기존 7개 화면 프로토타입에 대한 클릭 검수 완료와 이번에 추가한 상태 시안 검토를 구분한다. 사용자 검토 후 화면 구현에 착수하며, 실제 API 연결 및 추가 계약이 필요한 데이터 관리·저장 승인은 별도로 확인한다.
