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
   - **Tech**: 활성화된 `Vercel AI SDK`, `Google GenAI SDK`, `Next.js` 공식 GitHub 저장소 어댑터를 조회한다.
   - **Finance**: `ThreadPoolExecutor`를 사용해 `Open DART`(국내 상장사 최근 공시)와 `Finnhub`(시세 + 글로벌 테크/금융 뉴스)를 병렬 조회한다.
   - **Career**: `공공데이터포털 ALIO` API에서 최신 공공기관 채용 공고를 조회한다.
3. **Intelligence Analyst (`analyst`)**:
   - 수집된 다분야 근거와 사용자 목표의 관련성, 사실(`facts`), 트레이드오프(`trade_offs`), 불확실성(`uncertainties`)을 구조화하고 `Knowledge Curator`에게 저장 판단을 위임한다.
4. **Knowledge Curator (`curator`)**:
   - `search_brain`으로 기존 저장 기억과의 중복 여부를 확인한다.
   - 신규 가치가 확인된 근거만 `save_candidate`로 저장 후보에 등록한다.

## 실시간 추적 및 안전장치

- 모든 도구 호출 시작(`before_tool`), 완료(`after_tool`), 오류(`failed`)는 `call_id` 및 `parent_call_id`와 함께 `RunEvent`로 DB에 즉시 기록된다.
- 명시적 `recall` 의도에서는 외부 출처와 LLM을 호출하지 않고 `Second Brain` 저장 기억만 조회한다.
- 도메인별 `domain_evidences` 중 `Open DART`, `Finnhub`, `ALIO` 공식 출처 결과는 다분야 큐레이션 과정에서 누락되지 않도록 함께 저장·연결한다.
