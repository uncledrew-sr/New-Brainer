"use client";

import Link from "next/link";
import ReviewPanel from "./review-panel";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

type Section = "home" | "brain" | "sources" | "settings";
type Memory = { id: string; title: string; summary: string; saved_at: string; save_reason?: string; evidence?: { title: string; url: string; fetched_at: string }[] };
type Source = { id: string; name: string; domain: string; rights_state: string; enabled: boolean; last_success_at: string | null; last_error: string | null };
type Run = { run_id: string; state: string; result: { facts?: string[]; analysis?: string; recommendation?: string; trade_offs?: string[]; sample?: boolean; uncertainties?: string[]; decision?: string; decision_reason?: string; relevance?: string; code?: string; observation?: string; evidence_refs?: { title: string; url: string }[]; memory_refs?: { id: string; title: string }[] }; evidence_refs: { title: string; url: string }[]; memory_refs: { id: string; title: string }[] };
type Activity = { seq: number; actor: string; tool: string | null; outcome: string; reason: string };
type UserProfile = { user_id: string; goal: string; allow_save: boolean; timezone: string; is_authenticated?: boolean };
const sampleGoal = "Next.js 앱 라우터 기반 AI 프로젝트 프로토타입 안정화 및 상반기 커리어 전환";
const sampleMemories: Memory[] = [
  { id: "sample-1", title: "기존 v4.0 스트리밍 구조 및 React 18 유지 결정 메모", summary: "프로토타입 데모 안정화를 위해 12월 중순까지 v4.0 고정 및 스트리밍 스키마 유지.", saved_at: "2026-12-01T09:20:00+09:00", save_reason: "향후 SDK 업데이트 브리핑이 도착했을 때 판단하는 기준 기억으로 저장했습니다.", evidence: [{ title: "Vercel AI SDK 문서", url: "https://sdk.vercel.ai/docs", fetched_at: "2026-12-01T18:20:00+09:00" }] },
  { id: "sample-2", title: "2026 포트폴리오 및 AI 프로덕트 목표", summary: "에이전트 협업 기반 개인 생산성 도구 프로토타입 완성 및 실무 네트워킹.", saved_at: "2026-11-30T09:20:00+09:00", save_reason: "현재 개인 목표와 연결된 기준 기억입니다.", evidence: [] },
  { id: "sample-3", title: "ALIO 공공기관 AI 인턴십 모집", summary: "공공데이터 활용 및 AI 모델 실무 지원 인턴십 상반기 채용 일정.", saved_at: "2026-11-28T09:20:00+09:00", evidence: [] },
  { id: "sample-4", title: "서울시 청년 월세 지원 및 주거 정책 개편", summary: "월 최대 20만 원 지원 대상 확대 및 온라인 신청 서류 체크리스트.", saved_at: "2026-11-27T09:20:00+09:00", evidence: [] },
];
const sampleSources: Source[] = [
  { id: "sample-tech", name: "Vercel AI SDK Docs", domain: "sdk.vercel.ai", rights_state: "verified", enabled: true, last_success_at: "2026-12-03T08:30:00+09:00", last_error: null },
  { id: "sample-career", name: "고용24 · ALIO 공공채용", domain: "work24.go.kr · alio.go.kr", rights_state: "verified", enabled: true, last_success_at: "2026-12-03T08:15:00+09:00", last_error: null },
  { id: "sample-policy", name: "정부24 · 지자체 청년정책 포털", domain: "youth.seoul.go.kr · youth.jeju.kr", rights_state: "verified", enabled: true, last_success_at: "2026-12-02T19:00:00+09:00", last_error: null },
  { id: "sample-finance", name: "Toss Securities (토스증권)", domain: "tossinvest.com", rights_state: "unverified", enabled: false, last_success_at: null, last_error: null },
  { id: "sample-mirror", name: "비공식 기술 커뮤니티 요약 피드", domain: "community-mirror.dev", rights_state: "unverified", enabled: false, last_success_at: null, last_error: "공식 도메인 검증에 실패했습니다." },
];
const demoKey = "new-brainer-demo-v1";
async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const token = typeof window !== "undefined" ? localStorage.getItem("new-brainer-token") : null;
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (token && !headers.has("Authorization")) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`/api${path}`, { ...init, headers, credentials: "include" });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    if (data.detail?.run_id && path === "/v1/runs") return api<T>(`/v1/runs/${data.detail.run_id}`);
    throw new Error(data.detail?.message || data.message || `요청 실패 (${response.status})`);
  }
  return response.json();
}
function dateLabel(value: string) { return new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(value)); }

export default function Workspace({ section }: { section: Section }) {
  const router = useRouter();
  const params = useSearchParams();
  const [mode, setMode] = useState<"demo" | "api">("api");
  const [goal, setGoal] = useState(sampleGoal);
  const [draft, setDraft] = useState(sampleGoal);
  const [allowSave, setAllowSave] = useState(true);
  const [memories, setMemories] = useState<Memory[]>(sampleMemories);
  const [sources, setSources] = useState<Source[]>(sampleSources);
  const [run, setRun] = useState<Run | null>(null);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [query, setQuery] = useState(params.get("q") || "");
  const [sourceQuery, setSourceQuery] = useState("");
  const [selected, setSelected] = useState(params.get("memory") || "sample-1");
  const [quick, setQuick] = useState<"closed" | "commands" | "answer">("closed");
  const [question, setQuestion] = useState("Vercel AI SDK v4.2 업데이트 지금 적용해도 될까?");
  const [working, setWorking] = useState(false);
  const [notice, setNotice] = useState("");
  const [homeState, setHomeState] = useState("Default");
  const [showActivity, setShowActivity] = useState(false);
  const opener = useRef<HTMLElement | null>(null);
  const input = useRef<HTMLInputElement | null>(null);
  const pendingRequest = useRef<{ question: string; key: string; body: string } | null>(null);
  const [hydrated, setHydrated] = useState(false);
  const [briefingStatus, setBriefingStatus] = useState("not_run");
  const [memoryDetail, setMemoryDetail] = useState<Memory | null>(null);
  const [briefings, setBriefings] = useState<{ run_id: string; state: string; result: Run["result"] & { sample?: boolean } }[]>([]);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [authUsername, setAuthUsername] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState("");

  useEffect(() => {
    try {
      const stored = localStorage.getItem("new-brainer-mode");
      setMode(stored === "demo" ? "demo" : "api");
      const data = JSON.parse(localStorage.getItem(demoKey) || "null");
      if (data && data.mode !== "api") {
        setGoal(data.goal || sampleGoal); setDraft(data.goal || sampleGoal);
        setAllowSave(data.allowSave ?? true); setMemories(data.memories || sampleMemories); setSources(data.sources || sampleSources);
      }
      pendingRequest.current = JSON.parse(sessionStorage.getItem("new-brainer-pending") || "null");
    } catch { /* Corrupt local state can be replaced on the next save. */ }
    setHydrated(true);
  }, []);
  useEffect(() => {
    if (!hydrated) return;
    localStorage.setItem("new-brainer-mode", mode);
    if (mode === "demo") localStorage.setItem(demoKey, JSON.stringify({ mode, goal, allowSave, memories, sources }));
  }, [hydrated, mode, goal, allowSave, memories, sources]);
  useEffect(() => {
    setRun(null); setActivity([]); setMemoryDetail(null); setBriefings([]);
    if (mode === "api") { setGoal(""); setDraft(""); setMemories([]); setSources([]); }

  }, [mode]);
  const loadUserData = () => {
    if (mode !== "api") return;
    api<UserProfile>("/v1/auth/me").then(me => setUser(me)).catch(() => setUser(null));
    Promise.allSettled([
      api<{ goal: string; allow_save: boolean }>("/v1/settings"),
      api<{ items: Memory[] }>("/v1/memories"),
      api<{ items: Source[] }>("/v1/sources")
    ]).then(([settings, saved, connected]) => {
      if (settings.status === "fulfilled") {
        setGoal(settings.value.goal);
        setDraft(settings.value.goal);
        setAllowSave(settings.value.allow_save);
      }
      if (saved.status === "fulfilled") setMemories(saved.value.items);
      if (connected.status === "fulfilled") setSources(connected.value.items);
      if ([settings, saved, connected].some(r => r.status === "rejected")) {
        setNotice("일부 정보를 불러오지 못했습니다. API 상태를 확인해 주세요.");
      }
    });
  };

  useEffect(() => {
    loadUserData();
  }, [mode]);

  async function handleLogin(usernameToLogin?: string) {
    const target = (usernameToLogin || authUsername).trim();
    if (!target) {
      setAuthError("사용자 ID를 입력해 주세요.");
      return;
    }
    setAuthLoading(true);
    setAuthError("");
    try {
      const res = await api<{ user_id: string; token: string; goal: string; allow_save: boolean }>("/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ username: target })
      });
      localStorage.setItem("new-brainer-token", res.token);
      setUser({ user_id: res.user_id, goal: res.goal, allow_save: res.allow_save, timezone: "Asia/Seoul", is_authenticated: true });
      setGoal(res.goal);
      setDraft(res.goal);
      setAllowSave(res.allow_save);
      setShowAuthModal(false);
      setAuthUsername("");
      setNotice(`'${res.user_id}' 계정으로 로그인되었습니다.`);
      const [saved, connected] = await Promise.all([
        api<{ items: Memory[] }>("/v1/memories"),
        api<{ items: Source[] }>("/v1/sources")
      ]);
      setMemories(saved.items);
      setSources(connected.items);
      api<{ items: typeof briefings; status: string }>(`/v1/briefings?date=${date}`).then(data => {
        setBriefings(data.items.filter(item => !item.result.sample));
        setBriefingStatus(data.status);
      });
    } catch (err: any) {
      setAuthError(err.message || "로그인에 실패했습니다.");
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleLogout() {
    try {
      await api("/v1/auth/logout", { method: "POST" });
    } catch { /* ignore */ }
    localStorage.removeItem("new-brainer-token");
    setUser(null);
    setNotice("로그아웃되었습니다.");
    loadUserData();
    api<{ items: typeof briefings; status: string }>(`/v1/briefings?date=${date}`).then(data => {
      setBriefings(data.items.filter(item => !item.result.sample));
      setBriefingStatus(data.status);
    });
  }
  useEffect(() => { const onKey = (event: KeyboardEvent) => { if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") { event.preventDefault(); opener.current = document.activeElement as HTMLElement; setQuick("commands"); } if (event.key === "Escape") closeQuick();
    const dialog = document.querySelector('[role="dialog"]');
    if (dialog && event.key === "Tab") {
      const controls = Array.from(dialog.querySelectorAll<HTMLElement>('button:not(:disabled), input, a[href]'));
      const first = controls[0], last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
      if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
    } }; window.addEventListener("keydown", onKey); return () => window.removeEventListener("keydown", onKey); }, []);
  useEffect(() => { if (quick === "closed") opener.current?.focus(); else input.current?.focus(); document.body.style.overflow = quick === "closed" ? "" : "hidden"; return () => { document.body.style.overflow = ""; }; }, [quick]);
  function switchMode(next: "demo" | "api") {
    if (next === mode) return;
    if (next === "demo") {
      let data = null;
      try { data = JSON.parse(localStorage.getItem(demoKey) || "null"); } catch { /* Restore defaults. */ }
      setGoal(data?.goal || sampleGoal); setDraft(data?.goal || sampleGoal);
      setAllowSave(data?.allowSave ?? true); setMemories(data?.memories || sampleMemories); setSources(data?.sources || sampleSources);
    }
    setMode(next);
  }
  function closeQuick() { setQuick("closed"); }
  useEffect(() => {
    const id = params.get("memory") || memories[0]?.id;
    if (mode !== "api" || section !== "brain" || !id) { setMemoryDetail(null); return; }
    let active = true;
    setMemoryDetail(null);
    api<Memory>(`/v1/memories/${encodeURIComponent(id)}`).then(detail => { if (active) setMemoryDetail(detail); }).catch(error => { if (active) setNotice(error.message); });
    return () => { active = false; };
  }, [mode, section, params, memories]);
  function openQuick() { opener.current = document.activeElement as HTMLElement; setQuick("commands"); }
  function openMemory(id?: string) { if (!id) return; setSelected(id); router.push(`/brain?memory=${encodeURIComponent(id)}`); closeQuick(); }
  async function research(intentOverride?: "research" | "compare" | "recall") {
    if (working || !question.trim()) return;
    setWorking(true); setNotice("");
    if (mode === "demo") { setQuick("answer"); setWorking(false); return; }
    const intentPayload = intentOverride ? { intent: intentOverride } : {};
    if (pendingRequest.current?.question !== question || intentOverride) {
      pendingRequest.current = { question, key: crypto.randomUUID(), body: JSON.stringify({ question, parent_run_id: run?.run_id, ...intentPayload }) };
      sessionStorage.setItem("new-brainer-pending", JSON.stringify(pendingRequest.current));
    }
    try {
      let result = await api<Run>("/v1/runs", { method: "POST", headers: { "Idempotency-Key": pendingRequest.current!.key }, body: pendingRequest.current!.body });
      setQuick("answer");
      while (result.state === "running") {
        setRun(result);
        const detail = await api<Run & { activities: Activity[] }>(`/v1/runs/${result.run_id}`);
        setActivity(detail.activities);
        result = detail;
        if (result.state === "running") await new Promise(resolve => setTimeout(resolve, 1000));
      }
      setRun(result);
      const detail = await api<{ activities: Activity[] }>(`/v1/runs/${result.run_id}`);
      setActivity(detail.activities);
      pendingRequest.current = null; sessionStorage.removeItem("new-brainer-pending");
      if (result.state === "failed") setNotice("실행을 완료하지 못했습니다. 활동과 오류를 확인한 뒤 다시 실행해 주세요.");
      setMemories((await api<{ items: Memory[] }>("/v1/memories")).items);
    }
    catch (error) { setNotice(error instanceof Error ? error.message : "조사에 실패했습니다."); } finally { setWorking(false); }
  }
  async function retryStorage() {
    if (!run || working) return;
    setWorking(true);
    try {
      setRun(await api<Run>(`/v1/runs/${run.run_id}/retry-save`, { method: "POST" }));
      setMemories((await api<{ items: Memory[] }>("/v1/memories")).items);
      setActivity((await api<{ activities: Activity[] }>(`/v1/runs/${run.run_id}`)).activities);
    } catch (error) { setNotice(String(error)); } finally { setWorking(false); }
  }
  async function saveGoal() { if (mode === "demo") { setGoal(draft.trim()); setNotice("목표가 저장되었습니다."); return; } try { const result = await api<{ goal: string }>("/v1/settings", { method: "PATCH", body: JSON.stringify({ goal: draft.trim() }) }); setGoal(result.goal); setNotice("목표가 저장되었습니다."); } catch (error) { setNotice(String(error)); } }
  async function setSave(value: boolean) { if (mode === "demo") { setAllowSave(value); return; } try { await api("/v1/settings", { method: "PATCH", body: JSON.stringify({ allow_save: value }) }); setAllowSave(value); } catch (error) { setNotice(String(error)); } }
  async function toggleSource(source: Source) { if (mode === "demo") { setSources(sources.map(item => item.id === source.id ? { ...item, enabled: !item.enabled } : item)); return; } try { await api(`/v1/sources/${source.id}`, { method: "PATCH", body: JSON.stringify({ enabled: !source.enabled }) }); setSources(sources.map(item => item.id === source.id ? { ...item, enabled: !item.enabled } : item)); } catch (error) { setNotice(String(error)); } }
  async function handleDeleteMemory(memoryId: string) {
    if (!confirm("이 기억을 삭제하시겠습니까?")) return;
    if (mode === "demo") {
      setMemories(memories.filter(m => m.id !== memoryId));
      if (selected === memoryId) setSelected("");
      setNotice("기억이 삭제되었습니다.");
      return;
    }
    try {
      await api(`/v1/memories/${memoryId}`, { method: "DELETE" });
      setMemories(memories.filter(m => m.id !== memoryId));
      if (selected === memoryId) setSelected("");
      setMemoryDetail(null);
      setNotice("기억이 성공적으로 삭제되었습니다.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "삭제에 실패했습니다.");
    }
  }
  const visibleMemories = memories.filter(item => `${item.title} ${item.summary}`.toLowerCase().includes(query.toLowerCase()));
  const memory = mode === "api" ? memoryDetail : memories.find(item => item.id === (params.get("memory") || selected)) || visibleMemories[0];
  const date = params.get("date") || new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Seoul" });
  useEffect(() => {
    if (mode !== "api" || section !== "home") return;
    let active = true;
    api<{ items: typeof briefings; status: string }>(`/v1/briefings?date=${date}`).then(data => { if (active) { setBriefings(data.items.filter(item => !item.result.sample)); setBriefingStatus(data.status); } }).catch(error => { if (active) setNotice(error.message); });
    return () => { active = false; };
  }, [mode, section, date]);


  return <div className="app-shell"><Link className="review-return" href="/review">전체 상태</Link><aside className="sidebar"><div className="sidebar-top"><Link href="/" className="brand"><img className="figma-icon" src="/figma/4f126.svg" alt="" /> New Brainer</Link><nav className="main-nav">{[["/", "Home", "home"], ["/brain", "Second Brain", "brain"], ["/sources", "Sources", "sources"]].map(([href, label, key]) => <Link key={href} href={href} className={`nav-item ${section === key ? "active" : ""}`}><img className="figma-icon" src={`/figma/${key === "home" ? "20ef9" : key === "brain" ? "5c8bf" : "537c9"}.svg`} alt="" />{label}</Link>)}</nav><div className="category-title">Categories</div><div className="category-list"><Link className="category" href="/brain">All Knowledge <em>{mode === "demo" ? 142 + Math.max(0, memories.length - 4) : memories.length}</em></Link>{["Tech & SDK", "AI & Career", "Housing & Policy", "Academic & Grants", "Personal Goals"].map(label => <Link key={label} className="category" href={`/brain?q=${encodeURIComponent(label)}`}>{label}</Link>)}</div></div><Link className={`settings-link ${section === "settings" ? "active" : ""}`} href="/settings">Settings</Link></aside>
    <div className="workspace"><header className="topbar">{section !== "settings" ? <div className="search-box"><img className="figma-icon" src="/figma/49ebf.svg" alt="" /><input placeholder={section === "sources" ? "Filter providers or domains..." : "Search saved knowledge..."} value={section === "sources" ? sourceQuery : query} onChange={event => section === "sources" ? setSourceQuery(event.target.value) : setQuery(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && section !== "sources") router.push(`/brain?q=${encodeURIComponent(query)}`); }} /></div> : <strong>Settings</strong>}<div className="topbar-actions"><button className="quick-launch" onClick={openQuick}><span>Ask your second brain...</span><kbd>Cmd + K</kbd></button>{mode === "api" && (user?.is_authenticated ? <div className="user-badge-group"><span className="user-pill" title={`인증 계정: ${user.user_id}`}><span className="user-id-tag">ID:</span> {user.user_id}</span><button className="auth-btn logout-btn" onClick={handleLogout}>로그아웃</button></div> : <button className="auth-btn login-btn" onClick={() => setShowAuthModal(true)}>로그인</button>)}</div></header>
    <div className="main-content">{params.get("state") && <ReviewPanel id={params.get("state")!} />}{notice && <p className="status-note" role="status">{notice}</p>}<div className="mode-switch"><button className={mode === "demo" ? "selected" : ""} onClick={() => switchMode("demo")}>Sample Data</button><button className={mode === "api" ? "selected" : ""} onClick={() => switchMode("api")}>API Data</button></div>
      {section === "home" && <><div className="title-row"><div><label className="date-label">브리핑 날짜 <input type="date" value={date} onChange={event => router.push(`/?date=${event.target.value}`)} /></label><h1>Daily Briefing</h1></div></div><section className="goal-card"><div><span className="goal-label">Active Personal Goal</span><p>{goal}</p></div><Link className="edit-goal" href="/settings">Edit goal</Link></section>{mode === "demo" && <div className="state-tabs">{["Default", "First-run", "No-change", "Loading", "Partial failure", "Insufficient evidence"].map(state => <button key={state} className={homeState === state ? "selected" : ""} onClick={() => setHomeState(state)}>{state}</button>)}</div>}{mode === "api" ? <div><p role="status">{({ not_run: "조사 실행 전", running: "조사 진행 중", changes: "확인된 변화", no_change: "변화 없음", partial: "일부 결과 확인 실패", insufficient: "근거 부족", failed: "조사 실패" } as Record<string, string>)[briefingStatus]}</p>{briefings.length ? briefings.map(item => <article className="brief-card" key={item.run_id}><div className="brief-body"><small>{item.result.sample ? "Sample Data" : "실제 실행"} · {item.state}</small><h2>{item.result.facts?.[0] || "실행 결과"}</h2><p>{item.result.analysis || "분석을 완료하지 못했습니다."}</p><p>{item.result.relevance}</p><p>{item.result.decision_reason}</p>{item.result.observation === "first_observation" && <small>최초 관측</small>}{item.result.evidence_refs?.map(ref => <a key={ref.url} href={ref.url} target="_blank" rel="noreferrer">{ref.title} [Link]</a>)}{item.result.memory_refs?.map(ref => <button key={ref.id} onClick={() => openMemory(ref.id)}>{ref.title}</button>)}</div></article>) : <div className="empty-state">{briefingStatus === "no_change" ? "확인된 변화가 없습니다." : "선택한 날짜에 실행한 조사가 없습니다."}</div>}</div> : homeState === "Default" ? <article className="brief-card"><div className="brief-meta"><span className="verified">Verified Change · Tech &amp; SDK</span><span>2026.12.03 08:30</span></div><div className="brief-body"><h2>Vercel AI SDK v4.2 스트리밍 훅 변경 및 React 19 호환성 패치</h2><p>공식 릴리스 노트에 따르면 useChat의 기본 스트리밍 프로토콜 옵션이 streamProtocol로 통합되었으며, React 19 환경에서의 동시성 렌더링 경고 수정이 포함되었습니다.</p></div><div className="brief-lower"><div><span className="meta-label">Why it matters</span><p>현재 프로젝트의 스트리밍 응답 흐름과 직접 연관되어 있어, 즉시 적용 시 하위 호환성 테스트가 필요합니다.</p></div><div><span className="meta-label">Related Memory</span><button className="text-link" onClick={() => openMemory("sample-1")}>기존 v4.0 스트리밍 구조 및 React 18 유지 결정 메모</button></div></div><div className="brief-footer"><a className="source-link" href="https://sdk.vercel.ai/docs" target="_blank" rel="noreferrer">sdk.vercel.ai/docs [Link]</a><span>Sample source</span><button onClick={openQuick}>Evaluate in Quick Brain</button></div></article> : <div className="empty-state">{homeState === "First-run" ? "첫 조사를 시작해 오늘의 브리핑을 만들어 보세요." : homeState === "No-change" ? "선택한 날짜에 확인된 변화가 없습니다." : homeState === "Loading" ? "브리핑을 불러오는 중입니다…" : homeState === "Partial failure" ? "일부 출처를 확인하지 못했습니다. 확인된 내용만 표시합니다." : "근거가 부족해 브리핑에 포함하지 않았습니다."}</div>}</>}
      {section === "brain" && <div className="brain-layout"><section className="brain-list-section"><div className="section-heading"><div><h1>Saved Knowledge</h1><small className="saved-count">저장된 기억 · {visibleMemories.length}건</small></div></div>{visibleMemories.length ? <div className="memory-list">{visibleMemories.map(item => <button key={item.id} type="button" className={`memory-item ${memory?.id === item.id ? "selected" : ""}`} onClick={() => openMemory(item.id)}><div className="memory-item-meta"><span className="topic-date-green">Tech &amp; SDK · {dateLabel(item.saved_at)}</span></div><strong className="memory-item-title">{item.title}</strong><p className="memory-item-summary">{item.summary}</p></button>)}</div> : <div className="empty-state">검색 결과가 없습니다.</div>}</section><section className="brain-detail-section">{memory ? <article className="memory-detail"><div className="detail-top"><span className="topic-date-green">Tech &amp; SDK · {dateLabel(memory.saved_at)}</span>{memory.evidence?.[0] && <a href={memory.evidence[0].url} target="_blank" rel="noreferrer" className="detail-source-link">원문 [Link]</a>}</div><h2>{memory.title}</h2><div className="detail-block"><h3>Summary</h3><p>{memory.summary}</p></div><div className="detail-block"><h3>Evidence &amp; Source</h3>{memory.evidence?.length ? memory.evidence.map(e => <a href={e.url} key={e.url} target="_blank" rel="noreferrer" className="detail-source-link">{e.title} [Link]</a>) : <p>연결된 근거가 없습니다.</p>}</div><div className="detail-block"><h3>Reason for Saving</h3><p>{memory.save_reason || "저장 이유를 확인할 수 없습니다."}</p></div><div className="detail-footer"><Link className="back-link" href={`/?date=${date}`}>Back to Daily Briefing</Link><div className="detail-footer-actions"><button type="button" className="btn-delete-memory" onClick={() => handleDeleteMemory(memory.id)}>삭제</button><button type="button" className="btn-ask-quick" onClick={openQuick}>Ask Quick Brain</button></div></div></article> : <div className="empty-state">기억을 선택해 상세 내용을 확인하세요.</div>}</section></div>}
      {section === "sources" && <><div className="section-heading"><div><h1>Connected Sources</h1><p>공식 검증이 완료된 제공자만 브리핑과 기억 생성에 사용됩니다.</p></div></div><div className="source-grid">{sources.filter(item => `${item.name} ${item.domain}`.toLowerCase().includes(sourceQuery.toLowerCase())).map(item => <article className="source-card" key={item.id}><div><small>{item.domain}</small><span className={item.enabled ? "ok" : "dim"}>{item.enabled ? "Active · Verified" : "Inactive · Unverified"}</span></div><h2>{item.name}</h2><p>{item.last_error || (item.enabled ? "검증된 공식 출처의 변경 사항을 확인합니다." : "접근과 이용 권한 확인 후 활성화됩니다.")}</p><footer><small>Last checked: {item.last_success_at ? dateLabel(item.last_success_at) : "Never"}</small>{item.rights_state === "verified" ? <button onClick={() => toggleSource(item)}>{item.enabled ? "Disable" : "Enable"}</button> : <button disabled title="출처 권리 검토 후 이용할 수 있습니다">Verification pending</button>}</footer></article>)}</div></>}
      {section === "settings" && <section className="updated-settings"><h1>Settings</h1><div className="review-card account-card"><div className="account-info-header"><h2>계정 및 세션</h2><span className="session-tag">{user?.is_authenticated ? "Cloud SQL 격리" : "데모/게스트"}</span></div><div className="account-info-row"><div><span className="meta-label">현재 계정 ID</span><strong className="account-user-id">{user?.is_authenticated ? user.user_id : (mode === "demo" ? "demo-user (샘플)" : (user?.user_id || "demo-user (게스트)"))}</strong><small className="session-status">{user?.is_authenticated ? "[Active] 활성 세션 (소유권 외래 키 격리 적용)" : "[Guest] 로그인되지 않음 (공용 데모 세션 사용)"}</small></div><div className="account-actions">{user?.is_authenticated ? <button onClick={handleLogout}>로그아웃</button> : <button className="primary" onClick={() => setShowAuthModal(true)}>로그인 / 계정 전환</button>}</div></div></div><div className="review-card"><h2>개인 목표</h2><p>Daily Briefing과 Agent 판단에 사용할 목표를 입력하세요.</p><input aria-label="개인 목표" value={draft} onChange={event => setDraft(event.target.value)} /><small>검증된 새 기억 자동 저장 · {allowSave ? "허용" : "꺼짐"}</small></div><div className="review-actions"><button onClick={saveGoal} disabled={!draft.trim()}>설정 저장</button><button onClick={() => setSave(!allowSave)}>{allowSave ? "새 기억 저장 끄기" : "새 기억 저장 켜기"}</button><button onClick={() => { const tech = sources[0]; if (tech) toggleSource(tech); }}>Tech 출처 사용 {sources[0]?.enabled ? "끄기" : "켜기"}</button></div><div className="review-card permissions"><small className="eyebrow">권한</small><h2>확인된 출처만 사용</h2><p>Tech · {sources[0]?.enabled ? "사용 허용" : "사용 중지"}<br/>Finance · 읽기 권한 및 이용권 확인 전 비활성<br/>Career·Policy · 공식 출처 검증 전 비활성</p><small>저장 허용을 끄더라도 기존 기억은 조회할 수 있습니다.</small></div><div className="review-actions"><Link href="/review?state=T-data">내 데이터 관리</Link><Link href="/review?state=X-schedule">예약 브리핑 · 확장</Link><Link href="/review?state=Q-confirm">저장 전 확인 · 선택 확장</Link></div></section>}

    </div></div>
    {quick !== "closed" && <div className="overlay" onMouseDown={event => { if (event.target === event.currentTarget) closeQuick(); }}><div className="answer-dialog" role="dialog" aria-modal="true" aria-label="Quick Brain"><div className="answer-head"><span>{quick === "answer" ? question : "Quick Brain"}</span><button onClick={closeQuick} aria-label="닫기">×</button></div>{quick === "commands" ? <div className="command-body"><input ref={input} value={question} onChange={event => setQuestion(event.target.value)} onKeyDown={event => { if (event.key === "Enter") research(); }} placeholder="질문을 입력하세요" /><small>Commands</small><button onClick={() => research("research")} disabled={working || !question.trim()}>{working ? "조사 중…" : "Evaluate SDK update decision"}</button><button onClick={() => research("compare")} disabled={working || !question.trim()}>Ask Intelligence Analyst</button><button onClick={() => research("recall")} disabled={working || !question.trim()}>Search Second Brain</button><small>Related Memory</small>{memories.slice(0, 2).map(item => <button key={item.id} onClick={() => openMemory(item.id)}>{item.title}</button>)}</div> : <><div className="answer-content">{mode === "api" && <p role="status">{run?.result.sample ? "테스트 샘플 실행" : "API 실행"} · {run?.state || "실행 중"} · {run?.result.decision}<br/>{run?.result.decision_reason}{run?.result.code === "storage_failed" && <button onClick={retryStorage}>저장 다시 시도</button>}</p>}<section className="recommendation"><span className="goal-label">Conditional Recommendation</span><strong>{mode === "demo" ? "12월 중순 데모 전까지는 v4.0을 유지하고, 다음 스프린트에서 React 19 호환성 검증 후 v4.2 적용을 권장합니다." : run?.result.recommendation || run?.result.analysis || "분석 결과를 불러오지 못했습니다."}</strong></section><div className="answer-grid"><div><span className="meta-label">Facts</span><p>{mode === "demo" ? "v4.2는 스트리밍 옵션 통합과 React 19 패치를 포함합니다." : run?.result.facts?.join(" ") || "확인된 사실이 없습니다."}</p></div><div><span className="meta-label">Relevant Saved Knowledge</span><p>{(mode === "demo" ? memories.slice(0, 1) : run?.memory_refs || []).map(item => item.title).join(" · ") || "관련 기억이 없습니다."}</p></div><div><span className="meta-label">Trade-offs</span><p>{mode === "demo" ? "즉시 적용은 전환 비용을 줄이지만 호환성 재검증이 필요합니다." : run?.result.trade_offs?.join(" · ") || "확인된 비교 결과가 없습니다."}</p></div><div><span className="meta-label">Uncertainty</span><p>{mode === "demo" ? "일부 개선 수치는 공식 문서에서 검증되지 않았습니다." : run?.result.uncertainties?.join(" ") || "추가 불확실성이 없습니다."}</p></div></div><button className="activity-row" onClick={() => setShowActivity(!showActivity)}>Agent Activity <span>{mode === "demo" ? "Sample activity" : `${activity.length} events`}</span></button>{showActivity && <div className="activity-container"><div className="agent-topology-row"><span className="agent-chip">Orchestrator</span><span className="agent-arrow">→</span><span className="agent-chip">Tech Agent</span><span className="agent-chip dim">Finance Agent</span><span className="agent-chip dim">Career Agent</span><span className="agent-arrow">→</span><span className="agent-chip">Analyst</span><span className="agent-arrow">→</span><span className="agent-chip">Curator</span></div><div className="activity-list">{activity.length ? activity.map(event => <p key={event.seq} className="activity-entry"><span className="activity-seq">#{event.seq}</span> <span className="activity-actor">[{event.actor}]</span> <span className="activity-tool">{event.tool || event.outcome}</span> <span className="activity-reason">{event.reason}</span></p>) : <p className="activity-empty">기록된 에이전트 이벤트가 없습니다.</p>}</div></div>}</div><div className="answer-footer"><a href={mode === "demo" ? "https://sdk.vercel.ai/docs" : run?.evidence_refs[0]?.url || "#"} target="_blank" rel="noreferrer">원문 열기 [Link]</a><button className="follow-up" onClick={() => setQuick("commands")}>Ask follow-up</button><button onClick={() => openMemory(mode === "demo" ? "sample-1" : run?.memory_refs[0]?.id)}>Open in Second Brain →</button></div></>}{quick === "commands" && <div className="command-footer">Closing restores screen and focus <span>Navigate &nbsp; Enter: Run &nbsp; Esc: Close</span></div>}</div></div>}
    {showAuthModal && <div className="overlay" onMouseDown={e => { if (e.target === e.currentTarget) setShowAuthModal(false); }}><div className="answer-dialog auth-dialog" role="dialog" aria-modal="true" aria-label="계정 로그인"><div className="answer-head"><span>계정 로그인 및 세션 전환</span><button onClick={() => setShowAuthModal(false)} aria-label="닫기">×</button></div><div className="auth-modal-body"><p className="auth-desc">사용자 ID를 입력하여 로그인하면 해당 사용자의 목표, 수집된 근거, 지식 기억 및 브리핑이 격리되어 관리됩니다.</p>{authError && <div className="auth-error-msg">{authError}</div>}<div className="auth-input-group"><label htmlFor="auth-username-input">사용자 ID (Username)</label><input id="auth-username-input" autoFocus type="text" placeholder="예: alice, smoke-user, developer-1" value={authUsername} onChange={e => setAuthUsername(e.target.value)} onKeyDown={e => { if (e.key === "Enter") handleLogin(); }} disabled={authLoading} /></div><div className="auth-quick-select"><small>빠른 계정 선택:</small><div className="quick-user-chips">{["smoke-user", "alice", "demo-user"].map(u => <button key={u} type="button" onClick={() => handleLogin(u)} disabled={authLoading}>{u}</button>)}</div></div><div className="auth-modal-actions"><button className="btn-cancel" onClick={() => setShowAuthModal(false)} disabled={authLoading}>취소</button><button className="btn-submit" onClick={() => handleLogin()} disabled={authLoading || !authUsername.trim()}>{authLoading ? "로그인 중…" : "로그인"}</button></div></div></div></div>}
  </div>;
}
