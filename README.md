# New Brainer

관심 분야(Tech, Finance, Career)와 세부 관심 키워드를 설정하면, 검증된 공식 출처와 실시간 웹 탐색(Google Search Grounding)을 통해 최신 변화를 병렬로 수집·분석하고 중복 없는 핵심 지식만 Second Brain에 저장·브리핑하는 개인 인텔리전스 웹 서비스다.

## 문서 구성

| 문서 | 다루는 내용 |
| --- | --- |
| [PRD](docs/PRD.md) | 제품 목표, 사용자 흐름, 기능 범위와 수용 기준 |
| [DESIGN](docs/DESIGN.md) | 화면 구조, 레이아웃, 컴포넌트, 색상 및 반응형 규격 |
| [AI](docs/AI.md) | 멀티 에이전트 역할, 병렬 위임, 도구 권한 및 종료 조건 |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | 웹 요청부터 Cloud SQL 저장 및 Cloud Scheduler까지의 실행 구조 |
| [DATABASE](docs/DATABASE.md) | 테이블 스키마, 소유권 격리, 마이그레이션 및 중복 방지 |
| [API](docs/API.md) | 인증, 실행, 브리핑, 기억, 출처, 설정 API 계약 |
| [DATA](docs/DATA.md) | 검증된 공식 출처 목록, 수집 범위 및 데이터 수명주기 |
| [ROADMAP](docs/ROADMAP.md) | 구현 완료 현황 및 향후 확장 계획 |
| [AGENTS](AGENTS.md) | 개발 에이전트 작업 지침 |

## 로컬 개발 실행

백엔드 실행:

```bash
uv venv .venv --python 3.12
UV_CACHE_DIR=/private/tmp/new-brainer-uv-cache uv pip install -r backend/requirements.txt
.venv/bin/alembic upgrade head
ALLOW_DEMO_AUTH=true PYTHONPATH=backend .venv/bin/uvicorn app.main:app --reload --port 8000
```

프런트엔드 실행:

```bash
cd frontend
npm install
npm run dev
```

로컬 기본 DB는 SQLite(`new_brainer.db`)이며, PostgreSQL 연동 시 `DATABASE_URL`을 설정한다.

## 프로덕션 운영 구성

- **Frontend (Cloud Run)**: `https://new-brainer-frontend-kzrl2ynwaq-du.a.run.app`
- **Backend (Cloud Run)**: `https://new-brainer-backend-kzrl2ynwaq-du.a.run.app` (`--no-cpu-throttling` 적용)
- **Database**: Google Cloud SQL for PostgreSQL 16 (`new-brainer-db`), Alembic 마이그레이션 `004_profile_domains` 적용
- **Secret Manager**: `new-brainer-db-url`, `gemini-api-key`, `scheduler-token`, `data-go-kr-api-key`, `dart-api-key`, `finnhub-api-key`, `google-client-id`
- **Cloud Scheduler**: `new-brainer-daily-briefing` (`0 * * * *`, `Asia/Seoul`) — 1시간 단위 자동 수집 및 브리핑 갱신
- **연동된 출처 (7종)**:
  - **Tech**: `Vercel AI SDK`, `Google GenAI SDK`, `Next.js` (공식 GitHub 릴리스/변경사항)
  - **Finance**: 금융감독원 `Open DART` 공시, `Finnhub` 글로벌 시세·뉴스
  - **Career**: 공공데이터포털 `ALIO` 공공기관 채용정보
  - **Web**: `Google Web Search` (Gemini Grounding 기반 실시간 웹 탐색 및 실제 URL 귀속)
- **배포**: `GCP_PROJECT_ID="iceu-702" GCP_REGION="asia-northeast3" ./deploy/deploy.sh`
- **검증**: `PYTHONPATH=backend .venv/bin/pytest backend/tests/ -v` (30 passed) 및 `cd frontend && npm run build` 통과
