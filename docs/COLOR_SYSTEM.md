# New Brainer 색상 시스템

2026-12-04. Figma 파일의 초안 Page 1과 MVP Desktop — Complete Review에 공통 색상 변수를 연결했다. 기본 팔레트 16개와 용도별 변수 21개를 사용한다.

## Figma에서 일괄 변경

Figma의 변수 목록에서 **New Brainer · Palette** 컬렉션을 연다. 예를 들어 **indigo/500** 값을 바꾸면 주요 버튼과 강조 아이콘이 함께 바뀐다. 기본 배경은 neutral/950, 카드 배경은 neutral/900, 주요 텍스트는 neutral/50을 변경한다.

특정 용도만 바꾸려면 **New Brainer · Color** 컬렉션에서 해당 변수의 참조를 변경한다. 예를 들어 color/action/primary의 참조를 바꾸면 주요 버튼에 적용할 색상을 별도로 정할 수 있다. 기존 개별 화면의 색상 입력 대신 이 변수들을 사용한다.

현재 제공하는 색상 모드는 승인된 Dark다. CSS 변수 이름도 Figma의 Web code syntax에 등록했다. 프론트엔드 구현 시 이 이름을 기준으로 연결한다.

## 기준 팔레트

| 변수 | 현재 값 |
| --- | --- |
| neutral/950 | #101114 |
| neutral/900 | #18191D |
| neutral/850 | #202127 |
| neutral/700 | #2C2D33 |
| neutral/400 | #9496A0 |
| neutral/50 | #F5F5F7 |
| indigo/500 | #6466F1 |
| indigo/200 | #B8C2FF |
| indigo/950 | #04002F |
| emerald/400 | #34D399 |
| red/400 | #FF5449 |
| white | #FFFFFF |
| black | #000000 |
| neutral/500 | #6B7280 |
| black/65 | rgba(0, 0, 0, 0.65) |
| white/12 | rgba(255, 255, 255, 0.12) |

## 용도별 색상

| 변수 | 참조하는 팔레트 | CSS 이름 |
| --- | --- | --- |
| color/bg/canvas | neutral/950 | `var(--color-bg-canvas)` |
| color/bg/surface | neutral/900 | `var(--color-bg-surface)` |
| color/bg/raised | neutral/850 | `var(--color-bg-raised)` |
| color/border/default | neutral/700 | `var(--color-border-default)` |
| color/text/primary | neutral/50 | `var(--color-text-primary)` |
| color/text/secondary | neutral/400 | `var(--color-text-secondary)` |
| color/action/primary | indigo/500 | `var(--color-action-primary)` |
| color/text/link | indigo/200 | `var(--color-text-link)` |
| color/status/danger | red/400 | `var(--color-status-danger)` |
| color/text/on-accent | indigo/950 | `var(--color-text-on-accent)` |
| color/status/success | emerald/400 | `var(--color-status-success)` |
| color/overlay/scrim | black | `var(--color-overlay-scrim)` |
| color/overlay/highlight | white | `var(--color-overlay-highlight)` |
| color/shadow/default | black/65 | `var(--color-shadow-default)` |
| color/action/secondary | neutral/850 | `var(--color-action-secondary)` |
| color/icon/default | neutral/400 | `var(--color-icon-default)` |
| color/icon/accent | indigo/500 | `var(--color-icon-accent)` |
| color/icon/soft | indigo/200 | `var(--color-icon-soft)` |
| color/icon/on-accent | indigo/950 | `var(--color-icon-on-accent)` |
| color/text/disabled | neutral/500 | `var(--color-text-disabled)` |
| color/effect/highlight | white/12 | `var(--color-effect-highlight)` |

## 투명도와 색상 변경

캡슐 런처·선택 테두리·오버레이의 기존 투명도는 각 레이어의 opacity에 유지한다. 그림자와 안쪽 하이라이트는 black/65와 white/12를 참조한다. 강조색을 바꿀 때는 버튼의 on-accent 텍스트와 링크의 가독성을 함께 확인한다.

## 검증

초안과 전체 상태 화면의 단색 채우기·테두리 5,124개 및 그림자 색상 41개에 변수 연결을 확인했다. Indigo 값을 임시로 변경해 주요 버튼·강조 아이콘의 참조 해석이 함께 바뀌는 것을 확인한 뒤 원래 색상으로 복원했다. 오버레이를 렌더해 투명도를 검수했다. 전체 상태 페이지의 클릭 제어 491개는 이전과 동일하다.

[전체 화면](https://www.figma.com/design/P1g5GMww0So1vYcfNV09uI/Prototype---New-Brainer?node-id=37-12)

