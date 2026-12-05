# 에이전트 실행 설계 (AI)

## 런타임 및 모델 구성

- **프레임워크**: Google ADK 2.16.0, `google-genai` 3.7.0 (Python 3.12)
- **기본 모델**: `gemini-3.5-flash-lite`
- **호출 예산**: `max_calls=30`, `timeout=110`초

## 멀티 에이전트 역할 및 협업 구조

1. **Orchestrator (`orchestrator`)**:
   - `Settings`에 저장된 활성 관심 분야(`domains`)와 세부 키워드(`goal`), 실행 의도(`research`, `recall`, `compare`)를 해석한다.
   - 필요에 따라 `Tech`, `Finance`, `Career` 도메인 에이전트에 조사를 위임하고, 결과를 `Intelligence Analyst`에게 전달한다.
2. **도메인 에이전트 (`tech`, `finance`, `career`)**:
   - **Tech**: 활성화된 `Vercel AI SDK`, `Google GenAI SDK`, `Next.js` 공식 GitHub 저장소 어댑터를 목표/질문에 맞춰 조회(최대 3회 예산)하고, `search_web`으로 최신 웹 정보를 병행 탐색한다.
   - **Finance**: `ThreadPoolExecutor`를 사용해 `Open DART`(국내 상장사 최근 공시)와 `Finnhub`(시세 + 글로벌 테크/금융 뉴스)를 병렬 조회한다.
   - **Career**: `공공데이터포털 ALIO` API에서 최신 공공기관 채용 공고를 조회한다.
   - **공통 웹 탐색 (`search_web`)**: `Google Web Search` 출처가 활성화(`enable_web_search=True`, `intent != "recall"`)되면 `Tech`, `Finance`, `Career` 각 도메인 에이전트가 공식 API 도구와 함께 `search_web` 도구를 직접 호출한다. `google.genai`의 `GoogleSearch` Grounding으로 최신 웹 정보를 조회하고 `grounding_metadata.grounding_chunks`의 실제 검증 URL만 추출해 해당 도메인 근거(`official-{domain}`)로 기록하며, 모델이 `search_web` 호출을 생략한 경우에도 파이프라인 종료 전 활성 도메인 기준으로 보완 실행한다. 외부 웹 본문은 비신뢰 데이터로만 취급한다.
3. **Intelligence Analyst (`analyst`)**:
   - 수집된 다분야 근거와 사용자 목표의 관련성, 사실(`facts`), 트레이드오프(`trade_offs`), 불확실성(`uncertainties`)을 구조화하고 `Knowledge Curator`에게 저장 판단을 위임한다.
4. **Knowledge Curator (`curator`)**:
   - `search_brain`으로 기존 저장 기억과의 중복 여부를 확인한다.
   - 신규 가치가 확인된 근거만 `save_candidate`로 저장 후보에 등록한다.

## 실시간 추적 및 안전장치

- 모든 도구 호출 시작(`before_tool`), 완료(`after_tool`), 오류(`failed`)는 `call_id` 및 `parent_call_id`와 함께 `RunEvent`로 DB에 즉시 기록된다.
- 명시적 `recall` 의도에서는 외부 출처·웹 검색과 LLM을 호출하지 않고 `Second Brain` 저장 기억만 조회한다.
- 도메인별 `domain_evidences` 중 `Open DART`, `Finnhub`, `ALIO`, `Google Web Search` 결과는 다분야 큐레이션 과정에서 누락되지 않도록 함께 저장·연결한다.
