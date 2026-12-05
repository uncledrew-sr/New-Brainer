# 출처 및 데이터 운영 (DATA)

## 활성화된 검증 출처 (7종)

`Sources` 화면에서 출처 단위로 1:1 분리 관리하며, 사용자가 개별적으로 `Enable` / `Disable`할 수 있다.

| 출처 ID 접두어 | 출처명 | 분야 | 수집 대상 및 방식 |
| --- | --- | --- | --- |
| `vercel-ai-` | Vercel AI SDK | `tech` | `vercel/ai` 공식 GitHub `package.json` 및 `CHANGELOG.md` 버전 변경사항 |
| `google-genai-` | Google GenAI SDK | `tech` | `googleapis/python-genai` 공식 GitHub 릴리스 노트 |
| `nextjs-` | Next.js | `tech` | `vercel/next.js` 공식 GitHub 릴리스 노트 |
| `finance-dart-` | Open DART | `finance` | 금융감독원 Open DART 최근 7일 상장사 주요 공시 목록 |
| `finance-finnhub-` | Finnhub | `finance` | Finnhub 실시간 시세(Quote) 및 글로벌 테크·금융 뉴스(병렬 조회) |
| `career-alio-` | 공공데이터포털 ALIO | `career` | 기획재정부 ALIO 공공기관 최신 채용 공고 |
| `web-search-` | Google Web Search | `tech` / `finance` / `career` | 각 도메인 에이전트 내 `search_web` 도구(Gemini Search Grounding) 및 `grounding_chunks` 실제 URL 추출 |

## 데이터 수집 및 저장 원칙

- **URL 정규화 및 귀속**: 모든 근거는 원문 링크(`canonical_url`), 제목, 조회 시각(`fetched_at`), 출처 귀속을 보존하며, 긴 URL은 프런트엔드에서 줄바꿈(`overflow-wrap: anywhere`) 처리한다.
- **중복 방지 및 독립 저장**: 출처별로 `topic_key`와 `version_key`를 생성해 동일 버전의 반복 수집 시 기억을 중복 생성하지 않고 `excluded`로 기록한다. 단, 기본 출처가 중복 제외되더라도 `domain_evidences`(실시간 웹 검색, `Open DART`, `Finnhub`, `ALIO`, 추가 SDK)에 새로운 근거가 포함되면 각각 독립적으로 중복 검증 후 `Evidence`와 `Memory`로 저장한다.
- **타임스탬프 갱신**: 브리핑 또는 조사 실행이 성공하면 해당 실행에서 실제로 활용된 활성 검증 출처의 `last_success_at`을 갱신해 `Sources`의 `Last checked`에 반영한다.
- **소유권 격리**: 모든 `Source`, `Evidence`, `Memory`, `Run`, `Decision` 레코드는 `owner_id` 단위로 분리 저장되며 타 사용자의 데이터에 접근할 수 없다.
