# New Brainer 데스크톱 화면 검토 목록

2026-12-04. 로컬 PRD P1–P7과 Notion 기획서의 최신 MVP 범위를 대조해 Figma에 48개 화면·상태를 구성했다. 기존 승인 Page 1에 이어 새 페이지 **MVP Desktop — Complete Review**를 개발 전 검토 대상으로 사용한다.

[전체 화면 검토 프로토타입](https://www.figma.com/proto/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=40-3947&starting-point-node-id=40%3A3947)

## 적용한 범위와 결정

기본 네 화면과 Quick Brain의 정상·진행·빈 결과·오류·권한·저장 판단 상태를 제공한다. 모바일은 사용자 결정에 따라 후속 범위다. 데이터 내보내기·삭제는 기획서의 데이터 관리 원칙에 따라 시안을 추가했다. Scheduler와 저장 전 확인은 확장임을 화면에 표시했다. 추가 API 계약이 필요한 기능은 기존 API에 자동으로 구현된 것으로 간주하지 않는다.

승인본의 어두운 표면, Inter와 JetBrains Mono, 사이드바와 기본 카드 구조를 재사용했다. 초안 스타일 반영 후 새 상태 화면도 Inter와 JetBrains Mono로 통일했다. 한글 글리프는 초안과 같은 Figma 대체 글꼴 처리를 따른다. 컴포넌트·변수로 공통 버튼, 카드, 활동 행과 내비게이션을 재사용한다. 예시 출처 정보와 SDK 버전 설명은 시안 데이터다.

프로토타입은 상태별 클릭 이동으로 결과를 보여준다. 실제 AI 실행, 입력 저장, 파일 다운로드와 데이터 삭제는 프론트엔드·백엔드 구현 시 연결한다. Quick Brain의 상태 검토 프레임은 기억 화면 위 오버레이 모습을 보여주며 닫기는 Second Brain 기본 화면으로 이동한다. 앱에서는 호출 화면과 포커스·스크롤로 복귀하도록 구현한다.

## 요구사항 대조

| PRD | 대응 화면 |
| --- | --- |
| P1 조사·실제 활동 표시 | Q-input, Q-running, Q-result, Q-activity, Q-research |
| P2 영속 기억·중복 제외·보류 | B-default, B-saved, Q-duplicate, Q-held, Q-saveerror |
| P3 기억 기반 선택지 비교 | Q-result, Q-follow, Q-nosave |
| P4 브리핑 날짜와 실행 상태 | H-default, H-date, H-first, H-loading, H-none, H-partial, H-evidence |
| P5 출처·설정·허용 범위 | S-default부터 S-none, T-default, T-off, T-sourceoff, T-saved, T-error, T-invalid |
| P6 공통 Quick Brain 호출·복귀 | 네 화면의 런처, Q-input과 상태별 닫기 |
| P7 실패와 근거 부족 | H-partial, H-evidence, B-error, S-error, S-denied, Q-error, Q-partial, Q-held |
| 기획서 데이터 관리 | T-data, T-export, T-delete, T-deleted, T-dataerror |
| 후속 확장 | Q-confirm, X-schedule, X-active, X-stopped |

## 전체 화면과 프레임 링크

| 식별자 | 화면·상태 | 검토 동작 |
| --- | --- | --- |
| [T-default](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-432) | Settings · 개인 목표와 실행 권한 | 설정 저장 / 새 기억 저장 끄기 |
| [H-first](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-550) | Daily Briefing · 아직 첫 조사를 실행하지 않았습니다 | 첫 조사 시작 / 목표 설정 |
| [H-loading](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-655) | Daily Briefing · 브리핑을 준비하고 있습니다 | 실행 상태 보기 / 이전 브리핑 |
| [H-none](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-760) | Daily Briefing · 오늘 확인한 새로운 변화가 없습니다 | 다시 조사 / 저장된 기억 |
| [H-partial](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-865) | Daily Briefing · 일부 출처를 확인하지 못했습니다 | 확인된 변화 보기 / 실패 출처 확인 |
| [H-evidence](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-970) | Daily Briefing · 추가 확인이 필요한 정보가 있습니다 | 보류 내역 / 공식 출처 보기 |
| [H-date](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-1075) | 브리핑 날짜 선택 · 한국 시간 기준으로 조회합니다 | 12월 3일 보기 / 12월 2일 보기 |
| [B-empty](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-1180) | Second Brain · 아직 저장된 기억이 없습니다 | Quick Brain 열기 / 출처 확인 |
| [B-search](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-1285) | Second Brain 검색 · “스트리밍” 검색 결과 · 2건 | 첫 기억 열기 / 새 기억 열기 |
| [B-none](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-1390) | Second Brain 검색 · “모바일 SDK”와 일치하는 기억이 없습니다 | 전체 기억 보기 / 새 조사 |
| [B-loading](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-1495) | Second Brain · 기억을 불러오고 있습니다 | 불러온 기억 보기 |
| [B-error](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-1598) | Second Brain · 기억을 불러오지 못했습니다 | 다시 불러오기 / Home |
| [S-checking](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-1703) | Connected Sources · 공식 Tech 출처 확인 중 | 검사 결과 보기 |
| [S-success](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-1806) | Connected Sources · 공식 출처 연결을 확인했습니다 | 출처 목록 / 조사 시작 |
| [S-error](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-1911) | Connected Sources · 출처가 응답하지 않습니다 | 다시 검사 / 출처 설정 |
| [S-rights](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2016) | 읽기 전용 접근 및 이용권 검토 · Toss Securities · 비활성 | 출처 목록으로 / 검증 실패 상태 |
| [S-denied](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2121) | Connected Sources · 이 출처를 활성화할 수 없습니다 | 권리 확인 항목 / 출처 목록 |
| [S-none](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2226) | Connected Sources · 조건에 맞는 출처가 없습니다 | 검색 초기화 |
| [T-saved](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2329) | Settings · 목표와 허용 범위를 저장했습니다 | 브리핑으로 / 설정 계속 편집 |
| [T-error](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2434) | Settings · 변경 내용을 저장하지 못했습니다 | 다시 저장 / 설정으로 |
| [T-off](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2539) | 기억 저장 허용 범위 · 자동 저장을 껐습니다 | 저장 없이 질문 / 설정으로 |
| [T-data](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2644) | 내 데이터 관리 · 개인 목표와 기억을 관리합니다 | 내보내기 준비 / 삭제 요청 |
| [T-export](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2749) | 내 데이터 내보내기 · 파일이 준비되었습니다 | 설정으로 돌아가기 |
| [T-delete](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2852) | 개인 데이터 삭제 확인 · 삭제할 항목을 확인해 주세요 | 삭제 확인 / 취소 |
| [T-deleted](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-2957) | 데이터 삭제 완료 · 개인 데이터를 삭제했습니다 | 다시 시작 |
| [Q-running](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-3060) | Quick Brain · 공식 근거를 조사하고 있습니다 | 샘플 결과 보기 / 닫기 |
| [Q-activity](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-3176) | Quick Brain · Agent Activity · 근거 확인과 저장을 완료했습니다 | 답변으로 돌아가기 / 저장된 기억 |
| [Q-research](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-3292) | Quick Brain · 추가 조사 · 한 차례 더 근거를 확인합니다 | 추가 근거 부족 / 닫기 |
| [Q-held](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-3396) | Quick Brain · 이 정보의 저장을 보류했습니다 | 활동 내역 / 공식 출처 확인 |
| [Q-duplicate](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-3500) | Quick Brain · 같은 내용이 이미 기억에 있습니다 | 기존 기억 열기 / 다른 질문 |
| [Q-error](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-3604) | Quick Brain · 조사를 완료하지 못했습니다 | 다시 조사 / 저장 기억 보기 |
| [Q-partial](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-3708) | Quick Brain · 확인한 근거만으로 답변합니다 | 실패 출처 재검사 / 활동 보기 |
| [Q-saveerror](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-3812) | Quick Brain · 답변은 완료했지만 저장하지 못했습니다 | 저장 재시도 / 답변으로 |
| [Q-nosave](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-3916) | Quick Brain · 저장 없이 답변했습니다 | 기존 기억 열기 / 저장 설정 |
| [Q-confirm](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-4020) | Quick Brain · 저장 확인 · 이 답변을 기억에 저장할까요? | 저장 / 저장하지 않기 |
| [Q-follow](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-4124) | Quick Brain · 후속 질문 · 기존 맥락을 이어서 질문합니다 | 후속 질문 실행 / 이전 답변 |
| [X-schedule](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-4228) | 예약 브리핑 · 확장안 · 동의한 범위에서 자동 실행합니다 | 동의하고 예약 / 취소 |
| [X-active](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-4333) | 예약 브리핑 · 확장안 · 예약이 활성화되었습니다 | 예약 중지 / 설정으로 |
| [X-stopped](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-4438) | 예약 브리핑 · 확장안 · 예약을 중지했습니다 | 예약 다시 설정 / 설정으로 |
| [H-default](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=38-2) | Home · 확인된 변화 | 원문·화면 이동·Quick Brain |
| [B-default](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=38-198) | Second Brain · 기억 상세 | 원문·화면 이동·Quick Brain |
| [S-default](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=38-405) | Sources · 출처 목록 | 원문·화면 이동·Quick Brain |
| [B-saved](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=38-819) | Second Brain · 저장 완료 | 원문·화면 이동·Quick Brain |
| [Q-input](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-4543) | Quick Brain · 명령 입력 | 원문·화면 이동·Quick Brain |
| [Q-result](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=39-4683) | Quick Brain · 분석 결과 | 원문·화면 이동·Quick Brain |
| [T-sourceoff](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=43-4388) | 출처 사용 범위 · Tech 출처 사용을 껐습니다 | 기존 기억 보기 / 출처 다시 설정 |
| [T-invalid](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=43-4401) | Settings · 관심 목표를 입력해 주세요 | 목표 입력으로 / 취소 |
| [T-dataerror](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/New-Brainer?node-id=43-4414) | 내 데이터 관리 · 요청을 완료하지 못했습니다 | 요청 다시 확인 / 설정으로 |

## 검증과 다음 단계

48개 상태 프레임의 레이어와 연결 목적지를 구조 검사했다. 편집 가능한 텍스트·프레임·벡터·컴포넌트를 사용하며, 화면 전체를 덮는 이미지 레이어는 없다. 주요 화면과 오버레이를 렌더해 버튼 크기·레이아웃을 보정했다. 상태 카드와 오버레이의 화면 하단 초과 여부를 점검했다.

다음 검토는 전체 상태 목록 → 관심 화면 → 버튼 → 전체 상태 복귀 순으로 진행한다. 사용자가 이 화면·문구·범위를 검토한 뒤 프론트엔드 구현으로 진행한다. 이 단계에서 완료한 것은 Figma 시안과 클릭 경로다.



## 초안 스타일 반영 후 검수

DESIGN v1.2의 타입·버튼·검색·카드·오버레이 스타일을 적용했다. 화면 구성 48개와 클릭 제어 491개의 동작 데이터는 앞선 검토본과 동일하다.
