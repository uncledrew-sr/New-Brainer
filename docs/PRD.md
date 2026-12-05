# New Brainer 제품 요구사항 (PRD)

## 제품 개요와 사용자 가치

기술·금융·커리어 분야의 변화를 매번 여러 채널에서 직접 추적하지 않아도, 사용자가 선택한 관심 분야와 키워드를 기준으로 검증된 공식 출처와 실시간 웹 탐색(Google Search Grounding)을 병렬로 조사·분석하고, 이미 알고 있는 내용은 중복 제외하며 신규 핵심 지식만 Second Brain에 축적하는 개인 인텔리전스 서비스다.

제품 가치는 **Discover -> Remember -> Decide** 순환으로 동작하며, 최종 의사결정은 사용자가 수행한다.

## 핵심 사용자 흐름

1. **인증**: Google OAuth 로그인(`POST /v1/auth/google`)으로 개인 세션을 생성한다. (비로그인 또는 로컬 개발 환경에서는 `demo-user` 기본 세션으로 동작)
2. **관심 분야 및 키워드 설정 (`Settings`)**: `Tech`, `Finance`, `Career` 분야 활성 여부와 24개 세부 관심 키워드 중 원하는 항목을 선택해 저장한다.
3. **자율 수집 및 브리핑 (`Home / Briefing`)**:
   - 수동 버튼(`정보 수집 명령`) 또는 1시간 주기 Cloud Scheduler(`0 * * * *`, `Asia/Seoul`)로 실행된다.
   - Orchestrator가 활성 분야에 맞는 도메인 에이전트(`Tech`, `Finance`, `Career`)를 호출하며, 각 도메인 에이전트는 공식 출처 API와 실시간 웹 탐색(`search_web`, 활성 시)을 함께 수행한다.
   - Intelligence Analyst가 사실·관련성·트레이드오프·불확실성을 정리하고, Knowledge Curator가 기존 기억과 중복 여부를 비교해 신규 항목만 저장한다.
   - 승인·저장된 지식만 Home `Briefing` 카드에 노출한다.
4. **지식 탐색 및 비교 질의 (`Second Brain` / `Quick Brain`)**:
   - `Second Brain`에서 카테고리별(Tech & SDK, Finance, AI & Career) 저장 기억과 원문 근거 링크를 조회하거나 삭제한다.
   - 전역 `Quick Brain`(`Cmd + K`)으로 저장된 기억을 즉시 검색하거나 새로운 질문·비교 질의를 실행한다.
5. **실시간 활동 관찰 (`Agent Activity`)**:
   - 우측 접이식 사이드바에서 Orchestrator, Tech, Finance, Career, Intelligence Analyst, Knowledge Curator의 상태와 실시간 도구 호출 로그를 확인한다.

## 기능 범위와 수용 기준

| ID | 영역 | 수용 기준 |
| --- | --- | --- |
| P1 | 조사 (Research) | 활성 출처와 Settings의 관심 분야/키워드 기준으로 Orchestrator가 담당 에이전트 및 웹 탐색을 위임하고 실제 출처 URL을 조회한다. Analyst가 사실·해석·불확실성을 구분한다. |
| P2 | 기억 (Remember) | Curator가 신규 근거에 저장 이유와 원문 링크를 연결해 저장하며, 동일 출처·버전 재실행 시 중복 제외(`excluded`)로 기록한다. |
| P3 | 판단 지원 (Decide) | 저장된 기억과 외부 근거를 바탕으로 선택지별 트레이드오프와 조건부 제안을 Quick Brain에서 제공한다. 단순 재검색(`recall`)으로 새 기억이 생기지 않는다. |
| P4 | 브리핑 (Briefing) | Home에서 최신 업데이트 시각과 Curator 승인(`saved`) 항목을 원문·기억 링크와 함께 표시한다. 중복·보류·실패는 브리핑 카드에서 제외한다. |
| P5 | 출처 및 설정 | `Sources`에서 7개 출처(공식 API 6종 + `Google Web Search`)별 `Enable`/`Disable` 상태를 제어하고, `Settings`에서 도메인·세부 키워드를 저장한다. 비활성 출처는 호출되지 않는다. |
| P6 | Quick Brain | `Cmd/Ctrl + K` 또는 상단 검색창으로 열고 닫을 수 있으며, 기존 화면 상태를 보존하고 포커스를 복원한다. |
| P7 | 실패 처리 | 외부 조회 실패나 근거 부족 시 실패 출처와 영향 범위를 기록하며, 미확인 사실을 브리핑에 포함하지 않는다. |

## 범위 제외 항목

- 금융 주문·결제 및 외부 행동 자동 승인
- 네이티브 OS 전역 단축키 및 외부 캘린더·할 일 관리 연동
- 샘플 데이터 모드(프로덕션 환경에서는 검증된 실제 API 데이터 및 Grounding 기반 웹 검색 결과만 사용)
