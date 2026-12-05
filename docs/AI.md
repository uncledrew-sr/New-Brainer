# 에이전트 실행 설계

## 2026-12-05 최종 구현 상태

ADK 2.16.0, google-genai 3.7.0과 Python 3.12를 uv.lock으로 고정했다. 기본 모델은 `gemini-3.5-flash-lite`이며, 다분야(Tech, Finance, Career) 6개 에이전트 협업에 맞춰 모델 호출 예산은 최대 24회·90초다.

- **Orchestrator**: Settings의 선택 분야(`domains`)와 목표(`goal`)를 기준으로 `Tech`, `Finance`, `Career` 도메인 에이전트를 병렬 호출하고, 결과를 `Intelligence Analyst`에게 전달한다.
- **Tech**: `Vercel AI SDK`, `Google GenAI SDK`, `Next.js` 공식 GitHub 저장소를 조회한다.
- **Finance**: `Open DART`(국내 상장사 최근 공시) + `Finnhub`(미국 빅테크 시세 및 뉴스)를 실시간 조회한다.
- **Career**: `공공데이터포털 ALIO`(공공기관 채용정보)를 실시간 조회한다.
- **Intelligence Analyst & Knowledge Curator**: 목표 관련성과 트레이드오프를 분석하고, `search_brain` 중복 확인 후 신규 근거만 `save_candidate`로 저장한다.

실행 시작(`orchestrator started`), 도구 호출/반환(`before_tool`/`after_tool`), 오류(`failed`)를 `RunEvent`로 즉시 기록하여 프런트엔드 우측 `Agent Activity` 사이드바에서 500ms 폴링으로 실시간 시각화한다.

Tech의 changes 조회 후 release 조회를 한 번 추가할 수 있다. 이미 확인한 범위를 다시 호출해도 네트워크 재수집을 수행하지 않는다. 공식 릴리스는 최대 30건 범위에서 패키지 버전과 일치하는 태그를 찾으며 없으면 안정 배포 미확인 상태를 유지한다. 관련 기억은 검색어 토큰의 제목·요약 일치도, 저장 시각, ID로 최대 10개를 정렬한다.

실제 도구 콜백을 기록하고 call_id와 parent_call_id로 중첩 호출을 연결한다. 오프라인 테스트는 가짜 BaseLlm과 실제 ADK Runner·AgentTool을 사용한다. 고정 샘플 API 경로와 구분한다. 실제 Gemini 품질과 위임의 종단 검증은 인증 준비 후 별도 확인한다.

하나의 Google ADK 애플리케이션 안에 역할별 Agent를 두고 Gemini를 판단에 사용한다. 입력에는 사용자 목표, 허용 출처와 저장 권한, 최근 조사 이력, 실행 목적이 들어간다. 도구 이름은 구현 계약 제안이며 ADK 버전 및 AgentTool 호환성은 구현 시작 시 확인한다.

| 역할 | 판단 및 호출 | 반환 |
| --- | --- | --- |
| Orchestrator | 조사·재검색·비교 목적을 해석하고 필요 역할과 우선순위를 선택한다. 종료 조건과 남은 호출 예산을 관리한다. | 계획과 최종 응답, 부분 실패 |
| Tech | 승인된 기술 출처를 search_sources로 조회한다. | 원문 식별자, URL, 발행·확인 시각, 확인된 변경 |
| Intelligence Analyst | 목표 관련성과 근거를 평가한다. AgentTool로 Curator에 기억 조회 또는 저장 판단을 직접 위임한다. | 사실, 해석, 불확실성, 선택지와 조건 |
| Knowledge Curator | search_brain으로 기존 기억을 조회하고 권한·신규성·근거를 확인한다. save_candidate는 허용된 신규 항목에 사용한다. | recalled, saved, excluded, held 또는 needs_more_evidence |

예를 들어 “SDK를 지금 올릴까?”에는 먼저 기존 프로젝트 제약을 조회한다. Analyst는 Tech가 확인한 릴리스 근거와 기억을 연결해 즉시 적용과 보류의 조건을 설명한다. 원문에 호환성 정보가 없으면 그 조건을 명시한다.

재조사는 초기 제안으로 실행당 한 번만 허용한다. Curator가 필요한 근거를 구체적으로 반환하면 Analyst가 허용 출처를 다시 조회한다. 미해결이면 held와 이유를 반환한다. 도구 시간 초과·전체 예산 소진 시 확인된 부분만 전달한다. 병렬 조사는 독립적인 출처에 한하며 같은 기억에 대한 쓰기는 DB 고유 키로 보호한다.

실제 위임, 도구 시작·종료, 반환, 판단 결과를 run_id로 연결한다. 사용자에게는 짧은 결과 근거만 노출한다. Finance·Career·Policy는 [데이터 활성화 조건](DATA.md)을 통과한 도구만 등록한다.
