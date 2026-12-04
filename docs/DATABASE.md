# PostgreSQL 저장 계약

## 2026-12-04 구현과 마이그레이션

ORM은 backend/app/models.py에 위치한다. 시작 시 자동 create_all 대신 루트에서 `.venv/bin/alembic upgrade head`로 초기화·업그레이드한다. 001_ownership은 기존 자식 행의 소유자를 역산하고 사용자 복합 외래 키와 부모 고유 제약을 추가한다. 고아·교차 사용자 참조가 있으면 실패하며 데이터를 삭제하지 않는다. SQLite 배치 변경은 명시적 트랜잭션 안에서 수행하고 커밋 전 foreign_key_check를 실행한다. 002_call_links는 활동의 호출·부모 호출 ID를 추가한다. 003_user_sessions는 다중 사용자를 위한 인증 토큰 테이블(`user_sessions`)을 추가한다.

### GCP Cloud SQL for PostgreSQL 프로비저닝 (2026-12-05)

- 인스턴스: `new-brainer-db` (GCP `iceu-702`, 리전 `asia-northeast3`)
- 스펙: PostgreSQL 16 Enterprise Edition, `db-f1-micro` (공유 vCPU 1, 0.614 GB RAM), SSD 10GB, Single Zone, 자동 스토리지 확장 비활성화 (최소 비용 최적화).
- 연결 방식: Cloud Run 내장 Cloud SQL Auth Proxy (`--add-cloudsql-instances`)를 통한 Unix Domain Socket 연결.
- 자격 증명 관리: GCP Secret Manager `new-brainer-db-url` (`postgresql+psycopg://...`) 마운트.
- 데이터 이관: 로컬 SQLite(`new_brainer.db`)에 누적되었던 profiles(13), sources(13), evidence(6), runs(13), run_events(51), memories(1), decisions(7), user_sessions(19) 등 9개 테이블 전체 데이터를 Cloud SQL로 100% 마이그레이션 완료.

실행 접수와 모델 실행, 최종 저장은 별도 트랜잭션이다. 실제 활동은 짧은 독립 트랜잭션으로 보존하고 실행 행 잠금으로 seq를 할당한다. 최종 저장은 실행 행과 사용자 프로필을 잠근 후 동일 자료·버전을 재확인해 중복을 제외한다. 기억·근거 연결·판정·최종 실행 상태는 함께 커밋한다. 모델·외부 조회 중 이 잠금을 유지하지 않는다.

검증된 후보는 최종 저장 전에 실행 JSON의 내부 prepared 필드에 보존한다. 저장 실패 시 partial로 복구하고 저장 전용 재시도에서 권한을 다시 확인한다. API는 prepared와 내부 요청 스냅샷을 노출하지 않는다. 120초 경과 running은 서버 시작 및 사용자 실행 조회·요청 때 실패로 정리한다. 최종 저장은 잠근 실행 상태를 재확인하여 만료된 작업의 쓰기를 차단한다.

로컬 SQLite와 PostgreSQL에서 기존 데이터 백업 후 마이그레이션을 적용했다. SQLite 기존 기억 1건이 유지되었다. PostgreSQL 동시 실행 네 건은 saved 1건, excluded 3건, 기억 1건이었다. 검증 기록의 사용자와 ID는 plan.md를 따른다.

아래는 논리 모델이다. 사용자 소유 레코드는 모두 owner_id를 가지며 복합 외래 키로 다른 사용자의 레코드 참조를 막는다. 시각은 timestamptz로 저장하고 화면에서 Asia/Seoul로 변환한다.

| 테이블 | 주요 필드와 제약 |
| --- | --- |
| profiles | owner_id PK, goal, allow_save, timezone |
| sources | id, owner_id, name, domain, base_url, rights_state, enabled, last_success_at, last_error. 활성화는 권리 확인이 선행된다. |
| evidence | id, source_id, canonical_url, version_key, title, published_at(nullable), fetched_at, permitted_summary. 출처·URL·버전 조합은 소유자 내 유일하다. |
| runs | id, trigger, request_key, input_hash, state, started_at, ended_at, result. (owner_id, request_key) 유일. |
| run_events | run_id, seq, actor, tool, outcome, occurred_at, reason. 실행 내 seq 유일. |
| memories | id, topic_key, version_key, title, summary, save_reason, origin_run_id, saved_at. (owner_id, topic_key, version_key) 유일. |
| memory_evidence | memory_id, evidence_id 복합 키. 기억 하나에 여러 근거를 연결한다. |
| decisions | run_id, evidence_id, outcome, reason, memory_id(nullable). 제외·보류도 해당 실행에서 조회한다. |

저장 시 기억과 근거 연결, 판정 기록을 함께 커밋한다. 동시 삽입으로 고유 키가 충돌하면 기존 기억을 조회해 중복 제외로 기록한다. 같은 URL에서 새 버전이 확인되면 변경 근거를 붙여 이전 버전과 연결할 수 있게 topic_key를 유지한다.

Home은 소유자와 실행 시각 인덱스로 KST 날짜의 반개구간을 조회한다. Second Brain은 소유자·저장 시각 인덱스와 제목·요약 검색으로 시작한다. 개인 데이터 삭제 시 근거 연결과 파생 결과에 남은 개인 내용까지 처리하고 공유 원천의 소유 범위를 확인한다. 백업 보존기간과 삭제 반영 시점은 운영 전 확정한다.
