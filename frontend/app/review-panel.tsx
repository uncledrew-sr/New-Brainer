"use client";

import Link from "next/link";
import { reviewStates } from "./review-states";

const targets: Record<string, string[]> = {
  "H-first": ["Q-input", "T-default"], "H-loading": ["Q-running", "H-default"], "H-none": ["Q-input", "B-default"], "H-partial": ["H-default", "S-error"], "H-evidence": ["Q-held", "S-default"], "H-date": ["H-default", "H-none"],
  "B-empty": ["Q-input", "S-default"], "B-search": ["B-default", "B-saved"], "B-none": ["B-default", "Q-input"], "B-loading": ["B-default"], "B-error": ["B-loading", "H-default"],
  "S-checking": ["S-success"], "S-success": ["S-default", "Q-input"], "S-error": ["S-checking", "T-default"], "S-rights": ["S-default", "S-denied"], "S-denied": ["S-rights", "S-default"], "S-none": ["S-default"],
  "T-saved": ["H-default", "T-default"], "T-error": ["T-saved", "T-default"], "T-off": ["Q-nosave", "T-default"], "T-data": ["T-export", "T-delete"], "T-export": ["T-default"], "T-delete": ["T-deleted", "T-data"], "T-deleted": ["H-first"], "T-sourceoff": ["B-default", "T-default"], "T-invalid": ["T-default", "T-default"], "T-dataerror": ["T-data", "T-default"],
  "Q-running": ["Q-result", "B-default"], "Q-activity": ["Q-result", "B-saved"], "Q-research": ["Q-held", "B-default"], "Q-held": ["Q-activity", "S-default"], "Q-duplicate": ["B-default", "Q-input"], "Q-error": ["Q-running", "B-default"], "Q-partial": ["S-checking", "Q-activity"], "Q-saveerror": ["B-saved", "Q-result"], "Q-nosave": ["B-default", "T-default"], "Q-confirm": ["B-saved", "Q-nosave"], "Q-follow": ["Q-running", "Q-result"],
  "X-schedule": ["X-active", "T-default"], "X-active": ["X-stopped", "T-default"], "X-stopped": ["X-schedule", "T-default"],
};
export function stateHref(id: string) {
  const bases: Record<string, string> = { "H-default": "/", "B-default": "/brain", "B-saved": "/brain?memory=sample-1", "S-default": "/sources" };
  return bases[id] || `/review?state=${id}`;
}
export default function ReviewPanel({ id }: { id: string }) {
  const state = reviewStates.find(item => item.id === id);
  if (!state) return null;
  const overlay = id.startsWith("Q-");
  const card = <><article className="review-card"><small className="eyebrow">{"eyebrow" in state ? state.eyebrow : "디자인 검토 예시 · Sample Data"}</small><h2>{state.title.split(" · ").slice(1).join(" · ") || state.title}</h2><p>{"body" in state ? state.body : "이 화면은 샘플 상태입니다. 실제 실행 결과와 권한은 서버 응답을 기준으로 확인합니다."}</p><small>{"meta" in state ? state.meta : "Sample Data · 실제 서버 작업은 실행되지 않습니다."}</small></article><div className="review-actions">{state.actions.map((action, index) => <Link href={stateHref(targets[id]?.[index] || "H-default")} key={action}>{action}</Link>)}</div></>;
  if (overlay) return <div className="overlay review-overlay"><section className="answer-dialog" role="dialog" aria-modal="true" aria-label={state.title}><header><span>{state.title.split(" · ").slice(0,2).join(" · ")}</span><Link href="/brain">닫기</Link></header>{card}</section></div>;
  return <section className={`review-state ${id.startsWith("H-") ? "home" : ""}`}><h1>{state.title.split(" · ")[0]}</h1>{card}</section>;
}
