# New Brainer (뉴 브레이너)

관심 분야(Tech, Finance, Career)와 개인 목표를 설정하면, 검증된 공식 출처에서 최신 변화를 수집·분석하고 중복 없는 핵심 지식만을 Second Brain에 저장·브리핑하는 개인 인텔리전스 웹 서비스다. Home(`Briefing`)에서 최신 수집 결과를 확인하고 `정보 수집 명령`으로 에이전트 협업을 실시간으로 관찰하며, `Second Brain`과 전역 `Quick Brain`(`Cmd + K`)으로 저장된 지식과 원문 출처를 즉시 조회한다.

## 개발 기준 문서

| 문서 | 이 문서에서 결정하는 것 |
| --- | --- |
| [PRD](docs/PRD.md) | 사용자 흐름, MVP 범위와 수용 기준 |
| [DESIGN](docs/DESIGN.md) | Stitch 이전 화면 구조와 상호작용 |
| [AI](docs/AI.md) | 역할, 도구 권한, 위임과 종료 조건 |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | 웹 요청에서 영속 저장까지의 실행 경로 |
| [DATABASE](docs/DATABASE.md) | 소유권, 출처 관계, 중복 방지 |
| [API](docs/API.md) | 화면과 서버 사이의 요청·응답 계약 |
| [DATA](docs/DATA.md) | 출처 활성화 조건과 데이터 수명주기 |
| [ROADMAP](docs/ROADMAP.md) | 구현 순서와 시연 판정 |
| [STITCH_PROMPT](docs/STITCH_PROMPT.md) | Stitch에 붙여 넣을 영문 프롬프트 |
| [AGENTS](AGENTS.md) | 이 프로젝트에서 작업하는 개발 에이전트의 지침 |

현재 산출물은 명세다. 화면 시안 검토 후 DESIGN을 갱신하고 구현에 들어간다. 기술 문서의 경로·필드·상태값은 이 명세에서 제안하는 초기 계약이다.

## 로컬 MVP 실행

백엔드 의존성을 설치하고 API를 실행한다.

```bash
uv venv .venv --python 3.12
UV_CACHE_DIR=/private/tmp/new-brainer-uv-cache uv pip install -r backend/requirements.txt
.venv/bin/alembic upgrade head
ALLOW_DEMO_AUTH=true PYTHONPATH=backend .venv/bin/uvicorn app.main:app --reload --port 8000
```

별도 터미널에서 프런트를 실행한다.

```bash
cd frontend
npm install
npm run dev
```

기본 로컬 저장소는 `new_brainer.db`이며 PostgreSQL을 사용하려면 `DATABASE_URL`을 설정한다. 개발 세션은 `X-Demo-User` 헤더로 식별한다. `TECH_SOURCE_URL`은 권리와 접근을 확인한 출처만 설정한다.

## 프로덕션 운영 현황 (2026-12-05 기준)

- **프로덕션 Frontend**: `https://new-brainer-frontend-kzrl2ynwaq-du.a.run.app`
- **프로덕션 Backend**: `https://new-brainer-backend-kzrl2ynwaq-du.a.run.app`
- **데이터베이스**: Google Cloud SQL for PostgreSQL 16 (`new-brainer-db`), Alembic 마이그레이션 `004_profile_domains` 적용
- **보안 및 시크릿 관리**: GCP Secret Manager (`new-brainer-db-url`, `gemini-api-key`, `scheduler-token`, `data-go-kr-api-key`, `dart-api-key`, `finnhub-api-key`)
- **자동 스케줄러**: GCP Cloud Scheduler (`new-brainer-daily-briefing`, `0 * * * *`, `Asia/Seoul`) — **1시간 단위** 자동 정보 수집 및 브리핑 갱신
- **연동된 검증 출처**:
  - **Tech**: `Vercel AI SDK`, `Google GenAI SDK`, `Next.js` (공식 GitHub 릴리스/변경사항)
  - **Finance**: 금융감독원 `Open DART` 공시 + `Finnhub` 글로벌 시세·테크/금융 뉴스
  - **Career**: 공공데이터포털 `ALIO` 공공기관 채용정보
- **배포 방법**: `GCP_PROJECT_ID="iceu-702" GCP_REGION="asia-northeast3" ./deploy/deploy.sh` (상세 가이드는 [deploy/README.md](deploy/README.md) 참조)
- **검증**: 백엔드 회귀 테스트 26종(`PYTHONPATH=backend .venv/bin/pytest backend/tests/ -v`) 및 Next.js 프로덕션 빌드 통과.


## 근거와 이력

2026-12-03 기획서의 마지막 범위 결정과 사용자가 지정한 범위를 적용했다. 지정된 PRD 페이지는 조회 당시 삭제 표시와 빈 본문을 반환했다. 로컬 PRD는 읽을 수 있었던 기획서와 사용자 요청을 토대로 재구성했다. [Notion 기획서](https://app.notion.com/p/428fcbd585c881978613f080d0054df9?pvs=204) · [지정된 PRD v1.0](https://app.notion.com/p/42bfcbd585c88136b021d08e58a8ef23?pvs=204)
# New-Brainer
