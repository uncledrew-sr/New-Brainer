# 백엔드 API 계약

기본 경로는 `/v1`이며 프런트엔드 Next.js 프록시(`/api/[...path]`)가 세션을 전달한다. 모든 시각은 시간대가 포함된 ISO 8601 문자열로 반환한다.

## 인증 엔드포인트

| 메서드·경로 | 설명 |
| --- | --- |
| `GET /v1/auth/config` | 프런트엔드 Google Identity Services 초기화용 `google_client_id` 반환 |
| `POST /v1/auth/google` | Google ID Token 검증 후 사용자 세션 생성 및 토큰/쿠키 발급 |
| `GET /v1/auth/me` | 현재 인증된 사용자 ID, 타임존, `is_authenticated` 반환 |
| `POST /v1/auth/logout` | 현재 세션 토큰 무효화 및 쿠키 제거 |
| `POST /v1/auth/login` | `ALLOW_DEMO_AUTH=true` 환경에서만 허용되는 개발용 데모 로그인 |

## 실행 및 브리핑 엔드포인트

| 메서드·경로 | 입력 | 응답 및 동작 |
| --- | --- | --- |
| `POST /v1/runs` | `Idempotency-Key` 헤더, `question`/`goal`, `intent`(`research`\|`recall`\|`compare`), 선택 `source_ids` | 기본 비동기 실행 시 즉시 `state: "running"`과 `run_id` 반환(`sync=true` 시 동기 완료). 최초 201, 동일 키·입력 재조회 200, 충돌 409 |
| `GET /v1/runs/{id}` | 실행 ID | 실행 상태, `result`(`facts`, `fact_refs`, `analysis`, `relevance`, `recommendation`, `trade_offs`, `uncertainties`, `decision`, `decision_reason`, `domain_evidences`), `activities`, `evidence_refs`, `memory_refs` |
| `POST /v1/runs/{id}/retry-save` | 실행 ID | `storage_failed` 상태의 보존된 검증 후보로 모델 재호출 없이 저장만 재시도 |
| `GET /v1/briefings?date=YYYY-MM-DD` | KST 날짜 | `status`(`not_run`\|`running`\|`changes`\|`no_change`\|`partial`\|`insufficient`\|`failed`), `last_updated_at`, `items`, `saved_items` |
| `POST /v1/briefings/run` | 없음 | 현재 사용자의 수동 브리핑(`정보 수집 명령`)을 비동기로 실행 |

## 기억, 출처, 설정 엔드포인트

| 메서드·경로 | 입력 | 응답 및 동작 |
| --- | --- | --- |
| `GET /v1/memories?q=...` | 선택 검색어 | 소유자의 저장 지식 목록(`id`, `title`, `summary`, `category`, `save_reason`, `saved_at`, `origin_run_id`) |
| `GET /v1/memories/{id}` | 기억 ID | 기억 상세 및 연결된 근거(`evidence`) 목록 |
| `DELETE /v1/memories/{id}` | 기억 ID | 기억 및 근거 연결 삭제 |
| `GET /v1/sources` | 없음 | 소유자의 6개 검증 출처 목록(`id`, `name`, `domain`, `rights_state`, `enabled`, `last_success_at`, `last_error`) |
| `PATCH /v1/sources/{id}` | `enabled` | 검증된 출처 활성화/비활성화 토글 |
| `GET /v1/settings` | 없음 | `goal`, `domains`, `allow_save`, `timezone` 반환 |
| `PATCH /v1/settings` | `goal`, `domains`, `allow_save` 중 변경 필드 | 사용자 관심 분야 및 키워드 목표 갱신 |

## 내부 스케줄러 및 상태 엔드포인트

| 메서드·경로 | 인증 | 동작 |
| --- | --- | --- |
| `GET /health` | 공개 | 서버 및 PostgreSQL 연결 상태(`{"status":"ok","database":"connected"}`) 반환 |
| `POST /v1/internal/scheduler/briefing` | `X-Scheduler-Token` | Cloud Scheduler가 1시간 주기(`0 * * * *`, `Asia/Seoul`)로 호출하며 `scheduler-YYYY-MM-DD-HH-{owner}` 멱등 키로 실행 |
| `POST /v1/internal/scheduler/cleanup-failed-runs` | `X-Scheduler-Token` | 실패·만료된 실행 이력 정리(저장된 기억이 연결된 실행은 보존) |

## 오류 규격

오류 응답은 `code`, `message`, `retryable` 및 생성된 경우 `run_id`를 포함한다. `401`은 인증 필요, `403`은 권한 또는 활성 출처 없음 차단, `404`는 대상 없음, `409`는 멱등 키 충돌, `422`는 입력 유효성 오류, `503`은 외부 의존성 전체 장애를 의미한다.
