# PostgreSQL 저장 구조 (DATABASE)

## 스키마 및 마이그레이션

ORM 모델은 `backend/app/models.py`에 정의하며, 컨테이너 시작 및 로컬 초기화 시 Alembic(`.venv/bin/alembic upgrade head`)으로 스키마를 적용한다.

- `001_ownership`: 소유자(`owner_id`) 기반 복합 외래 키 및 중복 방지 고유 제약
- `002_call_links`: `run_events` 호출 추적(`call_id`, `parent_call_id`) 컬럼 추가
- `003_user_sessions`: 사용자 세션 토큰 테이블(`user_sessions`) 추가
- `004_profile_domains`: `profiles.domains` 컬럼(관심 분야 JSON 배열) 추가

## 프로덕션 데이터베이스 구성

- **인스턴스**: Google Cloud SQL for PostgreSQL 16 (`new-brainer-db`, 리전 `asia-northeast3`)
- **연결 방식**: Cloud Run 내장 Cloud SQL Auth Proxy(`--add-cloudsql-instances`)를 통한 Unix Domain Socket 통신
- **자격 증명**: GCP Secret Manager `new-brainer-db-url` 마운트

## 논리 테이블 모델

모든 사용자 소유 테이블은 `owner_id`를 가지며 복합 외래 키로 타 사용자 데이터 참조를 차단한다. 시각 컬럼은 `timestamptz`로 저장한다.

| 테이블 | 주요 컬럼 및 제약 |
| --- | --- |
| `profiles` | `owner_id` PK, `goal`, `domains`, `allow_save`, `timezone` |
| `sources` | `id`, `owner_id`, `name`, `domain`, `base_url`, `rights_state`, `enabled`, `last_success_at`, `last_error` |
| `evidence` | `id`, `source_id`, `canonical_url`, `version_key`, `title`, `published_at`, `fetched_at`, `permitted_summary` |
| `runs` | `id`, `owner_id`, `trigger`, `request_key`, `input_hash`, `state`, `started_at`, `ended_at`, `result_json` (`owner_id`, `request_key` 유일) |
| `run_events` | `run_id`, `seq`, `call_id`, `parent_call_id`, `actor`, `tool`, `outcome`, `occurred_at`, `reason` |
| `memories` | `id`, `owner_id`, `topic_key`, `version_key`, `title`, `summary`, `save_reason`, `origin_run_id`, `saved_at` (`owner_id`, `topic_key`, `version_key` 유일) |
| `memory_evidence` | `memory_id`, `evidence_id` 복합 키 |
| `decisions` | `run_id`, `evidence_id`, `outcome`, `reason`, `memory_id` |
| `user_sessions` | `token_hash` PK, `user_id`, `created_at`, `expires_at` |

## 트랜잭션 및 동시성 규칙

- 실행 접수, 에이전트 실행, 최종 저장은 분리된 트랜잭션으로 처리한다.
- `run_events`는 실행 행 잠금으로 `seq`를 부여해 짧은 독립 트랜잭션으로 즉시 커밋한다.
- 최종 저장 시 실행 행과 프로필을 잠근 뒤 동일 `topic_key` + `version_key` 존재 여부를 재확인한다. 이미 존재하면 `excluded` 판정으로 기록하고 중복 저장을 차단한다.
- 120초 이상 `running` 상태로 남은 비정상 실행은 `execution_expired`로 실패 처리한다.
