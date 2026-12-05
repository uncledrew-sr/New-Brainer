"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import Workspace from "../workspace";
import { reviewStates } from "../review-states";
import { stateHref } from "../review-panel";
import Link from "next/link";

function Review() {
  const id = useSearchParams().get("state");
  if (id) return <Workspace section={id.startsWith("H-") ? "home" : id.startsWith("S-") ? "sources" : id.startsWith("T-") || id.startsWith("X-") ? "settings" : "brain"} />;
  return <main className="review-catalog"><h1>New Brainer · 전체 화면 검토</h1><p>데스크톱 MVP · 48개 화면과 상태 / Scheduler·저장 승인 확장 포함<br/>샘플 상태를 눌러 확인하고 각 화면 하단의 전체 상태로 돌아오세요.</p><div className="review-links">{reviewStates.map(state => <Link href={stateHref(state.id)} key={state.id}>{state.id} · {state.title}<small>{state.actions.join(" / ")}</small></Link>)}</div></main>;
}
export default function Page() { return <Suspense><Review /></Suspense>; }
