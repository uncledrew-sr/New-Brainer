# New-Brainer 배포 및 컨테이너 실행 가이드

New-Brainer는 FastAPI 백엔드와 Next.js 16(Standalone) 프런트엔드로 구성된 멀티 에이전트 인텔리전스 시스템입니다.
운영 환경으로는 **Google Cloud Run** 및 **Docker Compose**를 공식 지원합니다.

---

## 1. Docker Compose를 통한 로컬 / 단일 인스턴스 실행

개발 또는 온프레미스 서버에서 전체 스택(PostgreSQL, Backend, Frontend)을 한 번에 실행할 수 있습니다.

### 실행 방법
```bash
# 1. Gemini API 키 환경변수 설정
export GEMINI_API_KEY="your-google-ai-studio-api-key"

# 2. 컨테이너 빌드 및 백그라운드 구동
docker compose up -d --build

# 3. 로그 확인
docker compose logs -f
```

- **Frontend**: `http://localhost:3000`
- **Backend API**: `http://localhost:8000`
- **Health check**: `http://localhost:8000/health`

---

## 2. Google Cloud Run 프로덕션 배포

### 사전 준비 (GCP)
1. **Google Cloud SDK (`gcloud`) 설치 및 로그인**:
   ```bash
   gcloud auth login
   gcloud config set project <YOUR_PROJECT_ID>
   ```
2. **필수 API 활성화**:
   ```bash
   gcloud services enable \
     run.googleapis.com \
     artifactregistry.googleapis.com \
     cloudbuild.googleapis.com \
     secretmanager.googleapis.com
   ```
3. **Secret Manager에 비밀 키 등록**:
   ```bash
   # Gemini API Key 등록
   echo -n "AIzaSy..." | gcloud secrets create new-brainer-gemini-key --data-file=-

   # PostgreSQL 연결 문자열 등록 (Cloud SQL 등)
   echo -n "postgresql+psycopg://user:pass@host:5432/dbname" | gcloud secrets create new-brainer-db-url --data-file=-
   ```

### 원클릭 배포 스크립트 실행
```bash
GCP_PROJECT_ID="your-project-id" GCP_REGION="asia-northeast3" ./deploy/deploy.sh
```

스크립트는 내부적으로 Cloud Build 설정 파일(`deploy/cloudbuild.backend.yaml`, `deploy/cloudbuild.frontend.yaml`)을 활용하여 임시 파일 조작 없이 안전하게 원격 컨테이너 빌드 및 Cloud Run 배포를 진행합니다.


### 시크릿 연결 (Cloud Run 서비스 업데이트)
```bash
gcloud run services update new-brainer-backend \
  --region="asia-northeast3" \
  --update-secrets="GEMINI_API_KEY=new-brainer-gemini-key:latest,DATABASE_URL=new-brainer-db-url:latest"
```

---

## 3. 컨테이너 아키텍처 및 보안 사양

1. **Backend (`backend/Dockerfile`)**:
   - 베이스: `python:3.12-slim` + `uv` 패키지 관리자
   - 실행 포트: `8080` (Cloud Run 호환)
   - 기동 시 `alembic upgrade head` 자동 실행하여 DB 스키마 동기화
   - 헬스체크: `/health` 엔드포인트 내장

2. **Frontend (`frontend/Dockerfile`)**:
   - 베이스: `node:20-alpine` (Multi-stage 빌드)
   - Next.js Standalone 최적화: `node_modules` 전체를 포함하지 않고 필요한 번들만 경량 복사 (~120MB)
   - `nextjs:nodejs` 비특권 시스템 계정으로 실행
   - 양방향 HTTP-only 세션 쿠키(`nb_session`) 프록시 완벽 지원

3. **인증 보안 사양**:
   - `ALLOW_DEMO_AUTH=false`: 프로덕션 배포 시 데모 헤더 바이패스가 원천 차단되며 실제 세션 토큰 인증만 허용됩니다.
