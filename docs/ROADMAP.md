# 구현 현황 및 확장 로드맵 (ROADMAP)

## 구현 완료 영역

| 영역 | 상태 | 구현 내용 |
| --- | --- | --- |
| 클라우드 인프라 | 완료 | Cloud Run(Frontend/Backend), Cloud SQL(PostgreSQL 16), Secret Manager(7종), Cloud Build 배포 스크립트 |
| 인증 및 세션 | 완료 | Google OAuth 로그인(`POST /v1/auth/google`), 서버 세션 토큰·쿠키, 사용자별 데이터 격리 |
| 멀티 에이전트 파이프라인 | 완료 | `Orchestrator` -> `Tech \| Finance \| Career` (공식 API + `search_web`) 병렬 조회 -> `Intelligence Analyst` -> `Knowledge Curator` |
| 공식 API 및 웹 검색 연동 (7종) | 완료 | `Vercel AI SDK`, `Google GenAI SDK`, `Next.js`, `Open DART`, `Finnhub`, `공공데이터포털 ALIO`, `Google Web Search` |
| 자동 스케줄러 | 완료 | GCP Cloud Scheduler (`0 * * * *`, `Asia/Seoul`) 1시간 주기 자동 수집 및 브리핑 갱신 |
| 웹 UI 및 반응형 | 완료 | Spotlight `Quick Brain`, `Second Brain`, `Sources` API별 제어, `Settings` 24개 키워드(Indigo), `Agent Activity` 실시간 사이드바, 모바일 반응형 |

## 향후 확장 후보

- **신규 공식 출처 추가**: 정책·지원사업 공식 Open API 등 권리 검증이 완료된 신규 도메인 어댑터 확장
- **맞춤형 Finnhub 종목 설정**: `Settings`에서 관심 해외 티커(예: `NVDA`, `AAPL`, `MSFT`)를 사용자가 직접 지정해 조회하도록 확장
- **알림 채널 연동**: 중요 변화 감지 시 웹 푸시 또는 이메일 요약 발송
