# DESIGN 명세

## 디자인 정체성 및 원칙

- 절제된 다크 톤 데스크톱 인터페이스와 선택적 글래스모피즘(상단 런처, Quick Brain 명령/결과 모달)을 사용한다.
- 본문·카드 읽기 표면은 불투명하게 유지해 가독성을 확보하고, 얇은 경계선과 명확한 타이포그래피 위계로 정보를 구분한다.
- UI 전역에서 이모지 사용을 금지하며 텍스트, 영문 라벨, SVG 아이콘, CSS 스타일링으로 상태를 표현한다.

## 레이아웃 구조

### 데스크톱 3단 레이아웃
- **좌측 내비게이션 (`220px`)**: `Briefing` (`/`), `Second Brain` (`/brain`), `Sources` (`/sources`), 하단 `Settings` (`/settings`) 및 Second Brain 카테고리 필터(`All`, `Tech & SDK`, `Finance`, `AI & Career`).
- **상단바 (`75px`)**:
  - 좌측 정렬: 모바일 메뉴 버튼(모바일 전용) + `Search or Ask (Cmd + K)` Quick Brain 런처.
  - 우측 정렬: `[계정 ID 뱃지 + 로그아웃]` 또는 `[로그인]` 버튼, 가장 우측에 `Agent View` 토글 버튼.
  - 계정 뱃지는 최대 너비(`210px`)와 말줄임(`ellipsis`)을 적용하며 `로그아웃` 버튼은 `white-space: nowrap; flex-shrink: 0`으로 줄바꿈 깨짐을 방지한다.
- **중앙 메인 콘텐츠**: 선택된 섹션의 본문 영역. 우측 `Agent Activity` 사이드바가 닫히면 메인 영역이 전체 폭으로 확장된다.
- **우측 `Agent Activity` 사이드바 (`360px`)**:
  - `width`, `padding`, `opacity`, `transform`에 `0.28s cubic-bezier(0.22, 1, 0.36, 1)` 트랜지션을 적용해 부드럽게 열리고 닫힌다.
  - 자동 하단 스크롤(`scrollIntoView`)을 사용하지 않아 실행 중 사용자의 현재 스크롤 위치를 유지한다.

### 태블릿·모바일 반응형 (`<= 960px`, `<= 640px`)
- `960px` 이하: 좌측 내비게이션은 햄버거 버튼 드로어로, 우측 `Agent Activity` 사이드바는 우측 슬라이드 오버레이로 전환된다.
- `640px` 이하: 카드 그리드 1열 전환 및 단축키 뱃지(`Cmd + K`) 숨김.

## 화면별 구성

### 1. Briefing (`/`)
- 상단 타이틀 `Briefing`, 최신 갱신 시각(`YYYY.MM.DD HH:MM`), `정보 수집 명령` 버튼 제공.
- Curator가 저장 승인(`decision === "saved"`)한 항목만 카드로 렌더링하며 요약, 관련성, 근거 링크, `Open in Second Brain`, `Evaluate in Quick Brain` 액션을 제공한다.

### 2. Second Brain (`/brain`)
- 좌측 검색바 + 기억 목록 카드, 우측 선택된 기억 상세(`Summary`, `Evidence & Source`, `Reason for Saving`, `Ask Quick Brain`, `Delete`).
- 긴 URL은 `overflow-wrap: anywhere`로 카드 경계 내부에 줄바꿈 처리한다.

### 3. Sources (`/sources`)
- 출처별 1:1 분리된 7개 검증 출처 카드(`Vercel AI SDK`, `Google GenAI SDK`, `Next.js`, `Open DART`, `Finnhub`, `공공데이터포털 ALIO`, `Google Web Search`)를 표시한다.
- 각 카드는 도메인, 상태(`Active · Verified` / `Inactive · Unverified`), `Last checked` 시각, `Enable` / `Disable` 버튼을 제공한다.

### 4. Settings (`/settings`)
- 두 개의 섹션 카드(`.review-card`, 카드 간 `gap: 24px`)로 구성된다.
  - **관심 분야 선택 (Domains)**: `Tech`, `Finance`, `Career` 토글 카드(활성 시 에메랄드 그린 강조).
  - **세부 관심 키워드 선택**: 분야별 8개씩 총 24개 최신 이슈 키워드 칩(선택 시 인디고 `#6366f1` / `#a5b4fc` 강조).
- 하단 `분야 및 키워드 저장` 버튼으로 저장한다.

### 5. Quick Brain (`Cmd + K`) & Google 로그인 모달
- Quick Brain: 중앙 유리 질감 오버레이 모달. `Search or Ask` 입력, `Second Brain Matches` 즉시 필터링 및 질의 실행 결과(`Facts`, `Analysis`, `Trade-offs`, `Uncertainties`) 표시.
- Google 로그인 모달: Google Identity Services 버튼을 `#131314` 배경의 캡슐형 컨테이너(`.google-btn-host`, `border-radius: 999px; overflow: hidden`)로 감싸 다크 모달과 이질감 없이 렌더링한다.

### 6. Agent Activity 우측 패널
- 상단 파이프라인: `Orchestrator` -> `Tech | Finance | Career` -> `Intelligence Analyst` -> `Knowledge Curator` 계층 카드 및 상태 점(활성 초록색, 실패 빨간색, 비활성/대기 회색). 각 도메인 에이전트의 공식 API 및 `search_web` 도구 호출은 해당 도메인 노드 하위의 실행 로그에 표시된다.
- 하단 실행 로그: `seq`, `actor`, `tool`, `outcome`, `reason` 실시간 스트림 표시.

## 색상 팔레트

| 용도 | 색상 값 |
| --- | --- |
| 캔버스 배경 | `#101114` |
| 카드·사이드바 표면 | `#18191D` |
| 보조·선택 표면 | `#202127` |
| 경계선 | `#2C2D33` |
| 주요 텍스트 | `#F5F5F7` |
| 보조 텍스트 | `#9496A0` |
| 주요 액션·키워드 선택 (Indigo) | `#6366F1` / `#6466F1` / `#A5B4FC` |
| 활성 도메인·실행 점 (Green) | `#34D399` |
| 오류·실패 (Red) | `#FF5449` |
