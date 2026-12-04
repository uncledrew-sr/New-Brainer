# New Brainer (뉴 브레이너)

한국어로 관심 목표를 입력하면, 허용된 출처에서 달라진 점을 찾아 기존 기억과 연결하는 개인 인텔리전스 웹 서비스다. Home에서 오늘의 변화를 훑고, Second Brain에서 근거를 다시 열고, 어느 화면에서든 Quick Brain으로 후속 질문을 한다.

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

## 컨테이너 및 프로덕션 배포

Docker Compose 로컬 실행 및 Google Cloud Run / Cloud SQL 배포 가이드는 [deploy/README.md](deploy/README.md)에 상세히 기술되어 있다.
- **로컬 전체 스택 실행**: `docker compose up -d --build`
- **Cloud Run & Cloud SQL 프로덕션 배포**: `GCP_PROJECT_ID="iceu-702" GCP_REGION="asia-northeast3" ./deploy/deploy.sh`
  - Cloud Run 백엔드 컨테이너와 Google Cloud SQL for PostgreSQL 16(`new-brainer-db`)이 Secret Manager(`new-brainer-db-url`)를 통해 안전하게 Unix Domain Socket으로 연결된다.
  - 프로덕션 Frontend: `https://new-brainer-frontend-kzrl2ynwaq-du.a.run.app`
  - 프로덕션 Backend: `https://new-brainer-backend-kzrl2ynwaq-du.a.run.app`


## 근거와 이력

2026-12-03 기획서의 마지막 범위 결정과 사용자가 지정한 범위를 적용했다. 지정된 PRD 페이지는 조회 당시 삭제 표시와 빈 본문을 반환했다. 로컬 PRD는 읽을 수 있었던 기획서와 사용자 요청을 토대로 재구성했다. [Notion 기획서](https://app.notion.com/p/428fcbd585c881978613f080d0054df9?pvs=204) · [지정된 PRD v1.0](https://app.notion.com/p/42bfcbd585c88136b021d08e58a8ef23?pvs=204)
# New-Brainer
