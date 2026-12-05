# 화면과 백엔드 API 계약 초안

## 2026-12-04 후속 구현 계약

POST /v1/runs는 question을 받고 goal을 호환 별칭으로 지원한다. 서로 다른 두 값을 함께 보내면 422다. `GET/PATCH /v1/settings`는 개인 목표(`goal`)와 활성 관심 분야(`domains`: `["tech", "finance", "career"]`)를 저장·조회하며, Orchestrator는 이를 기준으로 분야별 에이전트를 호출한다. intent를 생략하면 Orchestrator가 research, recall, compare를 선택한다. 명시적 recall은 외부 출처와 모델을 호출하지 않는다. parent_run_id와 memory_ids는 같은 사용자의 자료만 허용한다. Idempotency-Key는 최대 200자이며 동일 키의 응답 유실 복구는 같은 요청 본문으로 재시도한다.
비동기 실행 시 POST /v1/runs는 즉시 `state: "running"`과 `run_id`를 반환하고 백그라운드에서 에이전트를 실행하며, 프런트엔드는 `GET /v1/runs/{id}` 폴링으로 실시간 `activities`를 수신한다. (테스트/동기 호출 호환을 위해 `sync=true` 쿼리를 지원한다.)
`POST /v1/briefings/run`은 수동 트리거(`정보 수집 명령`)를 비동기로 실행한다. `GET /v1/briefings`는 Curator가 승인하여 저장한 지식 중심의 `saved_items`와 최신 갱신 시각 `last_updated_at`을 함께 반환한다.
`POST /v1/internal/scheduler/briefing`은 GCP Cloud Scheduler가 1시간 단위(`0 * * * *`, `Asia/Seoul`)로 호출하는 서비스 인증(`X-Scheduler-Token`) 전용 엔드포인트로, `scheduler-YYYY-MM-DD-HH-{owner}` 멱등 키를 사용한다.

결과에는 facts, fact_refs, analysis, relevance, recommendation, trade_offs, uncertainties, memory_refs, evidence_refs, decision, decision_reason, sample을 제공한다. fact_refs는 facts와 순서대로 대응하며 실제 근거 또는 검색 기억 ID를 참조한다. POST와 상세 GET은 저장된 동일 참조를 반환한다. 활동에는 seq, call_id, parent_call_id, actor, tool, outcome, reason을 제공한다. 호출 연결은 실제 도구 콜백에서 생성한다.

저장만 실패한 경우 partial과 code=storage_failed를 반환한다. POST /v1/runs/{id}/retry-save는 보존한 검증 후보로 저장만 재시도한다. 권한을 재확인하며 모델을 호출하지 않는다. 완료된 저장의 반복 요청은 같은 확정 결과를 반환한다. 내부 복구 후보와 개인 목표 스냅샷은 조회 응답에서 제외한다.

브리핑은 KST 반개구간을 사용하고 status를 not_run, running, changes, no_change, partial, insufficient, failed로 구분한다. observation은 first_observation, changed, no_change다. 변화 관측은 저장 허용 여부와 독립적이다. sample 실행은 실제 브리핑 집계에서 제외한다. 기존 items 계약을 유지한다.

개발 사용자 헤더는 ALLOW_DEMO_AUTH=true에서만 허용한다. MVP 단계에서는 로그인 UI를 제외하고 프런트엔드 프록시가 `X-Demo-User: demo-user`로 고정 호출한다. 실행 큐와 SSE는 이번 구현에 포함하지 않는다.

## 2026-12-04 실행 연결

`result`는 facts, analysis, recommendation, trade_offs, uncertainties와 서버 확정 decision, decision_reason, sample을 제공한다. sample=true는 명시적 테스트 실행이다. 최초 POST는 201, 동일 키 재조회는 200이며 evidence_refs와 memory_refs를 보존한다. failed 실행을 다시 조회하면 실패 상태를 반환하며 새로운 실행에는 새 키를 사용한다. 네트워크 응답이 유실된 재시도에는 기존 키를 유지한다.

`GET /briefings`는 KST 날짜의 실행을 items로 반환한다. 각 항목은 run_id, state, result를 포함한다. 모델·출처 호출 실패 시 실행을 failed로 저장하고 503과 run_id를 반환한다. 현재 개발 인증은 서버 프록시의 개발 사용자 설정을 사용하며 실제 로그인 검증은 배포 전 별도 연결한다.

기본 경로는 /v1이다. 사용자 엔드포인트는 인증된 세션에서 소유자를 얻는다. 시각은 시간대가 포함된 ISO 8601 문자열, 목록은 items와 next_cursor로 반환한다.

| 메서드·경로 | 입력 | 성공 결과 |
| --- | --- | --- |
| POST /runs | Idempotency-Key 헤더, goal, intent(research/recall/compare), 선택 source_ids | 최초 실행 201, 동일 키·입력 재조회 200. run_id, state, result, evidence_refs, memory_refs |
| GET /runs/{id} | 소유 실행 ID | 상태, 사실·분석·불확실성, seq 순서의 활동과 부분 오류 |
| GET /briefings?date=YYYY-MM-DD | 한국 날짜 | 실행 여부, 확인된 변화, 관련성, 원문·기억 참조, 실패 출처 |
| GET /memories?q=… | 선택 검색어·cursor | 저장 지식 목록 |
| GET /memories/{id} | 기억 ID | 요약, 저장 이유, 근거와 실행 링크 |
| GET /sources | 현재 사용자 | 분야, 권리 상태, 활성 여부, 최근 성공·오류 |
| PATCH /sources/{id} | enabled | 검증된 출처의 사용 여부 |
| GET /settings · PATCH /settings | 변경 시 goal, allow_save 중 변경할 필드 | 적용된 사용자 설정 |

POST /runs 예시 입력은 `{"goal":"관심 SDK의 변경을 확인해 줘","intent":"research"}`이다. 완료 상태는 succeeded, partial, failed 중 하나다. 처리 중인 중복 요청은 running 상태와 기존 run_id를 돌려준다. 같은 키로 다른 입력을 보내면 409다. 근거 항목에는 title, url, published_at, fetched_at이 들어간다. recalled·saved·excluded·held는 지식 판단 결과로 실행 상태와 구분한다.

오류는 code, message, retryable 및 생성된 경우 run_id를 반환한다. 401은 인증 필요, 404는 접근 가능한 항목 없음, 422는 잘못된 입력, 403은 권한 또는 데이터 정책 차단이다. 전체 외부 의존성 장애는 503, 부분 성공은 정상 응답의 partial과 실패 출처로 표현한다. 재시도는 동일 키로 상태부터 확인한다.

Scheduler 확장에서는 서비스 인증 전용 호출을 분리하고 사용자 요청 본문으로 예약 주체를 지정할 수 없게 한다. 예약 시각과 소유자로 만든 키를 같은 실행 서비스에 전달한다.
