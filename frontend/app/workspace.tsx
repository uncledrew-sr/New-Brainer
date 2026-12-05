"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

type Section = "home" | "brain" | "sources";
type Memory = {
  id: string;
  title: string;
  summary: string;
  saved_at: string;
  save_reason?: string;
  evidence?: { title: string; url: string; fetched_at: string }[];
};
type Source = {
  id: string;
  name: string;
  domain: string;
  rights_state: string;
  enabled: boolean;
  last_success_at: string | null;
  last_error: string | null;
};
type Run = {
  run_id: string;
  state: string;
  result: {
    facts?: string[];
    analysis?: string;
    recommendation?: string;
    trade_offs?: string[];
    uncertainties?: string[];
    decision?: string;
    decision_reason?: string;
    relevance?: string;
    code?: string;
    observation?: string;
    evidence_refs?: { title: string; url: string }[];
    memory_refs?: { id: string; title: string }[];
  };
  evidence_refs: { title: string; url: string }[];
  memory_refs: { id: string; title: string }[];
};
type Activity = {
  seq: number;
  actor: string;
  tool: string | null;
  outcome: string;
  reason: string;
  occurred_at?: string;
};
type UserProfile = {
  user_id: string;
  timezone: string;
  is_authenticated?: boolean;
};

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const token = typeof window !== "undefined" ? localStorage.getItem("new-brainer-token") : null;
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (token && !headers.has("Authorization")) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`/api${path}`, { ...init, headers, credentials: "include" });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    if (data.detail?.run_id && (path.startsWith("/v1/runs") || path.startsWith("/v1/briefings/run"))) {
      return api<T>(`/v1/runs/${data.detail.run_id}`);
    }
    throw new Error(data.detail?.message || data.message || `요청 실패 (${response.status})`);
  }
  return response.json();
}

function dateLabel(value: string) {
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function timeOnly(value?: string) {
  if (!value) return "";
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value));
}

export default function Workspace({ section }: { section: Section }) {
  const router = useRouter();
  const params = useSearchParams();
  const [memories, setMemories] = useState<Memory[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [run, setRun] = useState<Run | null>(null);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [query, setQuery] = useState(params.get("q") || "");
  const [sourceQuery, setSourceQuery] = useState("");
  const [selected, setSelected] = useState(params.get("memory") || "");
  const [quick, setQuick] = useState<"closed" | "commands" | "answer">("closed");
  const [question, setQuestion] = useState("");
  const [working, setWorking] = useState(false);
  const [notice, setNotice] = useState("");
  const [agentSidebarOpen, setAgentSidebarOpen] = useState(true);
  const opener = useRef<HTMLElement | null>(null);
  const input = useRef<HTMLInputElement | null>(null);
  const activityEndRef = useRef<HTMLDivElement | null>(null);
  const pendingRequest = useRef<{ question: string; key: string; body: string } | null>(null);
  const [briefingStatus, setBriefingStatus] = useState("not_run");
  const [memoryDetail, setMemoryDetail] = useState<Memory | null>(null);
  const [briefings, setBriefings] = useState<{ run_id: string; state: string; result: Run["result"] }[]>([]);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [authUsername, setAuthUsername] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState("");

  const date = params.get("date") || new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Seoul" });

  const loadBriefings = useCallback(async (targetDate: string) => {
    try {
      const data = await api<{
        items: typeof briefings;
        saved_items?: typeof briefings;
        status: string;
      }>(`/v1/briefings?date=${targetDate}`);
      const approved = data.saved_items || data.items.filter(item => item.state === "succeeded" && item.result.decision === "saved");
      setBriefings(approved);
      setBriefingStatus(data.status);
      const latestRun = data.items[0];
      if (latestRun && !run) {
        api<Run & { activities: Activity[] }>(`/v1/runs/${latestRun.run_id}`)
          .then(detail => setActivity(detail.activities || []))
          .catch(() => {});
      }
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "브리핑을 불러오지 못했습니다.");
    }
  }, [run]);

  const loadUserData = useCallback(() => {
    api<UserProfile>("/v1/auth/me").then(me => setUser(me)).catch(() => setUser(null));
    Promise.allSettled([
      api<{ items: Memory[] }>("/v1/memories"),
      api<{ items: Source[] }>("/v1/sources"),
    ]).then(([saved, connected]) => {
      if (saved.status === "fulfilled") setMemories(saved.value.items);
      if (connected.status === "fulfilled") setSources(connected.value.items);
      if ([saved, connected].some(r => r.status === "rejected")) {
        setNotice("일부 정보를 불러오지 못했습니다. API 상태를 확인해 주세요.");
      }
    });
  }, []);

  useEffect(() => {
    try {
      pendingRequest.current = JSON.parse(sessionStorage.getItem("new-brainer-pending") || "null");
    } catch {
      /* Ignore corrupt pending state */
    }
    loadUserData();
  }, [loadUserData]);

  useEffect(() => {
    if (section === "home") {
      loadBriefings(date);
    }
  }, [section, date, loadBriefings]);

  useEffect(() => {
    activityEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [activity.length]);

  const pollRun = useCallback(async (runId: string, onComplete?: (finalRun: Run) => void) => {
    let current = await api<Run & { activities: Activity[] }>(`/v1/runs/${runId}`);
    setRun(current);
    setActivity(current.activities || []);
    while (current.state === "running") {
      await new Promise(resolve => setTimeout(resolve, 500));
      current = await api<Run & { activities: Activity[] }>(`/v1/runs/${runId}`);
      setRun(current);
      setActivity(current.activities || []);
    }
    if (onComplete) onComplete(current);
    return current;
  }, []);

  async function triggerDailyBriefing() {
    if (working) return;
    setWorking(true);
    setNotice("");
    setAgentSidebarOpen(true);
    setActivity([]);
    try {
      const started = await api<Run>("/v1/briefings/run", { method: "POST" });
      setBriefingStatus("running");
      const finished = await pollRun(started.run_id);
      if (finished.state === "failed") {
        setNotice("데일리 브리핑 생성에 실패했습니다. 우측 에이전트 활동을 확인해 주세요.");
      }
      await Promise.all([
        loadBriefings(date),
        api<{ items: Memory[] }>("/v1/memories").then(d => setMemories(d.items)),
      ]);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "데일리 브리핑 실행에 실패했습니다.");
    } finally {
      setWorking(false);
    }
  }

  async function research(intentOverride?: "research" | "compare" | "recall", explicitQuestion?: string) {
    const q = (explicitQuestion ?? question).trim();
    if (working || !q) return;
    setWorking(true);
    setNotice("");
    setAgentSidebarOpen(true);
    const intentPayload = intentOverride ? { intent: intentOverride } : {};
    if (pendingRequest.current?.question !== q || intentOverride) {
      pendingRequest.current = {
        question: q,
        key: crypto.randomUUID(),
        body: JSON.stringify({ question: q, parent_run_id: run?.run_id, ...intentPayload }),
      };
      sessionStorage.setItem("new-brainer-pending", JSON.stringify(pendingRequest.current));
    }
    try {
      const started = await api<Run>("/v1/runs?async_mode=true", {
        method: "POST",
        headers: { "Idempotency-Key": pendingRequest.current!.key },
        body: pendingRequest.current!.body,
      });
      setQuick("answer");
      const finalRun = await pollRun(started.run_id);
      pendingRequest.current = null;
      sessionStorage.removeItem("new-brainer-pending");
      if (finalRun.state === "failed") {
        setNotice("실행을 완료하지 못했습니다. 우측 에이전트 활동 내역을 확인해 주세요.");
      }
      const saved = await api<{ items: Memory[] }>("/v1/memories");
      setMemories(saved.items);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "질의 실행에 실패했습니다.");
    } finally {
      setWorking(false);
    }
  }

  async function retryStorage() {
    if (!run || working) return;
    setWorking(true);
    try {
      const retried = await api<Run>(`/v1/runs/${run.run_id}/retry-save`, { method: "POST" });
      setRun(retried);
      const [saved, detail] = await Promise.all([
        api<{ items: Memory[] }>("/v1/memories"),
        api<{ activities: Activity[] }>(`/v1/runs/${run.run_id}`),
      ]);
      setMemories(saved.items);
      setActivity(detail.activities || []);
    } catch (error) {
      setNotice(String(error));
    } finally {
      setWorking(false);
    }
  }

  async function handleLogin(usernameToLogin?: string) {
    const target = (usernameToLogin || authUsername).trim();
    if (!target) {
      setAuthError("사용자 ID를 입력해 주세요.");
      return;
    }
    setAuthLoading(true);
    setAuthError("");
    try {
      const res = await api<{ user_id: string; token: string }>("/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ username: target }),
      });
      localStorage.setItem("new-brainer-token", res.token);
      setUser({ user_id: res.user_id, timezone: "Asia/Seoul", is_authenticated: true });
      setShowAuthModal(false);
      setAuthUsername("");
      setNotice(`'${res.user_id}' 계정으로 로그인되었습니다.`);
      loadUserData();
      if (section === "home") loadBriefings(date);
    } catch (err: unknown) {
      setAuthError(err instanceof Error ? err.message : "로그인에 실패했습니다.");
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleLogout() {
    try {
      await api("/v1/auth/logout", { method: "POST" });
    } catch {
      /* ignore */
    }
    localStorage.removeItem("new-brainer-token");
    setUser(null);
    setNotice("로그아웃되었습니다.");
    loadUserData();
    if (section === "home") loadBriefings(date);
  }

  async function toggleSource(source: Source) {
    try {
      await api(`/v1/sources/${source.id}`, {
        method: "PATCH",
        body: JSON.stringify({ enabled: !source.enabled }),
      });
      setSources(sources.map(item => (item.id === source.id ? { ...item, enabled: !item.enabled } : item)));
    } catch (error) {
      setNotice(String(error));
    }
  }

  async function handleDeleteMemory(memoryId: string) {
    if (!confirm("이 기억을 삭제하시겠습니까?")) return;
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

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        opener.current = document.activeElement as HTMLElement;
        setQuick("commands");
      }
      if (quick === "commands" && (event.metaKey || event.ctrlKey)) {
        if (event.key === "1") {
          event.preventDefault();
          research("recall");
        } else if (event.key === "2") {
          event.preventDefault();
          research("compare");
        } else if (event.key === "3") {
          event.preventDefault();
          research("research");
        }
      }
      if (event.key === "Escape") setQuick("closed");
      const dialog = document.querySelector('[role="dialog"]');
      if (dialog && event.key === "Tab") {
        const controls = Array.from(dialog.querySelectorAll<HTMLElement>("button:not(:disabled), input, a[href]"));
        const first = controls[0];
        const last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        }
        if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  useEffect(() => {
    if (quick === "closed") opener.current?.focus();
    else input.current?.focus();
    document.body.style.overflow = quick === "closed" ? "" : "hidden";
    return () => {
      document.body.style.overflow = "";
    };
  }, [quick]);

  useEffect(() => {
    const id = params.get("memory") || selected || memories[0]?.id;
    if (section !== "brain" || !id) {
      setMemoryDetail(null);
      return;
    }
    let active = true;
    api<Memory>(`/v1/memories/${encodeURIComponent(id)}`)
      .then(detail => {
        if (active) setMemoryDetail(detail);
      })
      .catch(error => {
        if (active) setNotice(error.message);
      });
    return () => {
      active = false;
    };
  }, [section, params, selected, memories]);

  function openQuick() {
    opener.current = document.activeElement as HTMLElement;
    setQuick("commands");
  }

  function openMemory(id?: string) {
    if (!id) return;
    setSelected(id);
    router.push(`/brain?memory=${encodeURIComponent(id)}`);
    setQuick("closed");
  }

  const visibleMemories = memories.filter(item =>
    `${item.title} ${item.summary}`.toLowerCase().includes(query.toLowerCase()),
  );
  const quickMatchingMemories = memories.filter(item =>
    !question.trim() || `${item.title} ${item.summary}`.toLowerCase().includes(question.toLowerCase()),
  );

  // Determine real-time agent node statuses from activity events
  const getAgentStatus = (actorName: string): "active" | "done" | "inactive" | "idle" => {
    if (actorName === "finance" || actorName === "career") {
      const hasEvents = activity.some(e => e.actor === actorName);
      if (!hasEvents) return "inactive";
    }
    const actorEvents = activity.filter(e => e.actor === actorName || (actorName === "orchestrator" && e.actor === "server"));
    if (actorEvents.length === 0) return "idle";
    const lastEvent = actorEvents[actorEvents.length - 1];
    if (lastEvent.outcome === "started" && (working || run?.state === "running")) return "active";
    return "done";
  };

  return (
    <div className={`app-shell ${agentSidebarOpen ? "with-agent-sidebar" : ""}`}>
      <aside className="sidebar">
        <div className="sidebar-top">
          <Link href="/" className="brand">
            <img className="figma-icon" src="/figma/4f126.svg" alt="" /> New Brainer
          </Link>
          <nav className="main-nav">
            {[
              ["/", "Home", "home"],
              ["/brain", "Second Brain", "brain"],
              ["/sources", "Sources", "sources"],
            ].map(([href, label, key]) => (
              <Link key={href} href={href} className={`nav-item ${section === key ? "active" : ""}`}>
                <img
                  className="figma-icon"
                  src={`/figma/${key === "home" ? "20ef9" : key === "brain" ? "5c8bf" : "537c9"}.svg`}
                  alt=""
                />
                {label}
              </Link>
            ))}
          </nav>
          <div className="category-title">Knowledge Base</div>
          <div className="category-list">
            <Link className="category" href="/brain">
              All Knowledge <em>{memories.length}</em>
            </Link>
            {["Tech & SDK", "AI & Career", "Finance"].map(label => (
              <Link key={label} className="category" href={`/brain?q=${encodeURIComponent(label)}`}>
                {label}
              </Link>
            ))}
          </div>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="search-box spotlight-mini-pill" onClick={section === "home" ? openQuick : undefined}>
            <img className="figma-icon" src="/figma/49ebf.svg" alt="" />
            <input
              placeholder={section === "sources" ? "Filter providers or domains..." : "Search Second Brain..."}
              value={section === "sources" ? sourceQuery : query}
              onChange={event =>
                section === "sources" ? setSourceQuery(event.target.value) : setQuery(event.target.value)
              }
              onKeyDown={event => {
                if (event.key === "Enter" && section !== "sources") {
                  router.push(`/brain?q=${encodeURIComponent(query)}`);
                }
              }}
            />
          </div>
          <div className="topbar-actions">
            <button className="quick-launch" onClick={openQuick}>
              <span>Search or Ask</span>
              <kbd>Cmd + K</kbd>
            </button>
            <button
              type="button"
              className={`auth-btn ${agentSidebarOpen ? "login-btn" : ""}`}
              onClick={() => setAgentSidebarOpen(!agentSidebarOpen)}
              title="실시간 에이전트 활동 사이드바"
            >
              Agent View
            </button>
            {user?.is_authenticated ? (
              <div className="user-badge-group">
                <span className="user-pill" title={`인증 계정: ${user.user_id}`}>
                  <span className="user-id-tag">ID:</span> {user.user_id}
                </span>
                <button className="auth-btn logout-btn" onClick={handleLogout}>
                  로그아웃
                </button>
              </div>
            ) : (
              <button className="auth-btn login-btn" onClick={() => setShowAuthModal(true)}>
                로그인
              </button>
            )}
          </div>
        </header>

        <main className="main-content">
          {notice && (
            <p className="status-note" role="status">
              {notice}
            </p>
          )}

          {section === "home" && (
            <>
              <div className="title-row">
                <div>
                  <label className="date-label">
                    브리핑 날짜{" "}
                    <input type="date" value={date} onChange={event => router.push(`/?date=${event.target.value}`)} />
                  </label>
                  <h1>Daily Briefing</h1>
                </div>
                <button
                  type="button"
                  className="btn-ask-quick"
                  onClick={triggerDailyBriefing}
                  disabled={working}
                >
                  {working ? "브리핑 생성 중…" : "오늘의 브리핑 생성"}
                </button>
              </div>

              <div className="briefing-status-bar">
                <span className="topic-date-green">
                  {({
                    not_run: "실행 전 · 자율 브리핑을 생성해 주세요",
                    running: "에이전트 협업 진행 중 · 우측 사이드바에서 실시간 확인 가능",
                    changes: `큐레이터 승인 완료 · 저장된 지식 ${briefings.length}건`,
                    no_change: "새로운 변화가 없어 저장된 브리핑이 없습니다",
                    partial: "일부 출처 확인 실패 · 승인된 항목만 표시합니다",
                    insufficient: "저장 기준을 충족한 새 지식이 보류되었습니다",
                    failed: "브리핑 수집에 실패했습니다",
                  } as Record<string, string>)[briefingStatus] || briefingStatus}
                </span>
              </div>

              {briefings.length > 0 ? (
                <div className="briefing-feed">
                  {briefings.map(item => (
                    <article className="brief-card" key={item.run_id}>
                      <div className="brief-meta">
                        <span className="topic-date-green">Curator Approved · Second Brain Saved</span>
                        <span>{item.result.observation || "verified"}</span>
                      </div>
                      <div className="brief-body">
                        <h2>{item.result.memory_refs?.[0]?.title || item.result.facts?.[0] || "검증된 브리핑 지식"}</h2>
                        <p>{item.result.analysis || "분석 요약을 불러오지 못했습니다."}</p>
                        {item.result.decision_reason && (
                          <p className="brief-reason">{item.result.decision_reason}</p>
                        )}
                      </div>
                      <div className="brief-footer">
                        <div className="brief-refs">
                          {item.result.evidence_refs?.map(ref => (
                            <a key={ref.url} className="source-link" href={ref.url} target="_blank" rel="noreferrer">
                              {ref.title} [Link]
                            </a>
                          ))}
                        </div>
                        {item.result.memory_refs?.[0] && (
                          <button type="button" onClick={() => openMemory(item.result.memory_refs?.[0]?.id)}>
                            Second Brain에서 보기
                          </button>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <div className="empty-state">
                  {briefingStatus === "running"
                    ? "Orchestrator가 분야별 에이전트에게 수집을 지시하고 있습니다…"
                    : "선택한 날짜에 큐레이터가 승인·저장한 브리핑 지식이 없습니다. 상단의 '오늘의 브리핑 생성'을 눌러 실행해 보세요."}
                </div>
              )}
            </>
          )}

          {section === "brain" && (
            <div className="brain-spotlight-container">
              <div className="section-heading">
                <div>
                  <h1>Second Brain</h1>
                  <small className="saved-count">저장된 지식 · {visibleMemories.length}건</small>
                </div>
              </div>

              <div className="spotlight-pill inline-brain-search">
                <svg className="spotlight-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <circle cx="11" cy="11" r="7" />
                  <path d="M21 21l-4.35-4.35" />
                </svg>
                <input
                  value={query}
                  onChange={e => setQuery(e.target.value)}
                  placeholder="Search Second Brain knowledge or sources..."
                />
              </div>

              <div className="brain-layout">
                <section className="brain-list-section">
                  {visibleMemories.length ? (
                    <div className="spotlight-card brain-list-glass">
                      {visibleMemories.map((item, idx) => (
                        <button
                          key={item.id}
                          type="button"
                          className={`spotlight-row memory-row ${memoryDetail?.id === item.id ? "selected" : ""}`}
                          onClick={() => openMemory(item.id)}
                        >
                          <div className="spotlight-row-left">
                            <svg className="spotlight-row-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                              <polyline points="14 2 14 8 20 8" />
                            </svg>
                            <div className="memory-row-text">
                              <span className="topic-date-green">Tech &amp; SDK · {dateLabel(item.saved_at)}</span>
                              <strong className="memory-item-title">{item.title}</strong>
                            </div>
                          </div>
                          <span className="spotlight-kbd">#{idx + 1}</span>
                        </button>
                      ))}
                    </div>
                  ) : (
                    <div className="empty-state">저장된 기억이 없거나 검색 결과가 없습니다.</div>
                  )}
                </section>

                <section className="brain-detail-section">
                  {memoryDetail ? (
                    <article className="spotlight-card memory-detail-glass">
                      <div className="detail-top">
                        <span className="topic-date-green">Tech &amp; SDK · {dateLabel(memoryDetail.saved_at)}</span>
                        {memoryDetail.evidence?.[0] && (
                          <a
                            href={memoryDetail.evidence[0].url}
                            target="_blank"
                            rel="noreferrer"
                            className="detail-source-link"
                          >
                            원문 출처 [Link]
                          </a>
                        )}
                      </div>
                      <h2>{memoryDetail.title}</h2>
                      <div className="detail-block">
                        <h3>Summary</h3>
                        <p>{memoryDetail.summary}</p>
                      </div>
                      <div className="detail-block">
                        <h3>Evidence &amp; Source</h3>
                        {memoryDetail.evidence?.length ? (
                          <div className="evidence-links">
                            {memoryDetail.evidence.map(e => (
                              <a
                                href={e.url}
                                key={e.url}
                                target="_blank"
                                rel="noreferrer"
                                className="detail-source-link"
                              >
                                {e.title} ({e.url})
                              </a>
                            ))}
                          </div>
                        ) : (
                          <p>연결된 근거가 없습니다.</p>
                        )}
                      </div>
                      <div className="detail-block">
                        <h3>Curator Save Reason</h3>
                        <p>{memoryDetail.save_reason || "저장 이유를 확인할 수 없습니다."}</p>
                      </div>
                      <div className="detail-footer">
                        <Link className="back-link" href={`/?date=${date}`}>
                          Back to Daily Briefing
                        </Link>
                        <div className="detail-footer-actions">
                          <button
                            type="button"
                            className="btn-delete-memory"
                            onClick={() => handleDeleteMemory(memoryDetail.id)}
                          >
                            삭제
                          </button>
                          <button type="button" className="btn-ask-quick" onClick={openQuick}>
                            Ask Quick Brain
                          </button>
                        </div>
                      </div>
                    </article>
                  ) : (
                    <div className="empty-state">기억을 선택해 상세 내용과 원문 출처를 확인하세요.</div>
                  )}
                </section>
              </div>
            </div>
          )}

          {section === "sources" && (
            <>
              <div className="section-heading">
                <div>
                  <h1>Connected Sources</h1>
                  <p>공식 검증이 완료된 출처만 Orchestrator의 자율 수집에 사용됩니다.</p>
                </div>
              </div>
              <div className="source-grid">
                {sources
                  .filter(item => `${item.name} ${item.domain}`.toLowerCase().includes(sourceQuery.toLowerCase()))
                  .map(item => (
                    <article className="source-card" key={item.id}>
                      <div>
                        <small>{item.domain}</small>
                        <span className={item.enabled ? "ok" : "dim"}>
                          {item.enabled ? "Active · Verified" : "Inactive · Unverified"}
                        </span>
                      </div>
                      <h2>{item.name}</h2>
                      <p>
                        {item.last_error ||
                          (item.enabled
                            ? "검증된 공식 출처의 변경 사항을 확인합니다."
                            : "접근과 이용 권한 확인 후 활성화됩니다.")}
                      </p>
                      <footer>
                        <small>Last checked: {item.last_success_at ? dateLabel(item.last_success_at) : "Never"}</small>
                        {item.rights_state === "verified" ? (
                          <button onClick={() => toggleSource(item)}>{item.enabled ? "Disable" : "Enable"}</button>
                        ) : (
                          <button disabled title="출처 권리 검토 후 이용할 수 있습니다">
                            Verification pending
                          </button>
                        )}
                      </footer>
                    </article>
                  ))}
              </div>
            </>
          )}
        </main>
      </div>

      {agentSidebarOpen && (
        <aside className="agent-sidebar" aria-label="실시간 에이전트 상호작용">
          <div className="agent-sidebar-header">
            <div>
              <h2>Agent Activity</h2>
              <span className={`live-badge ${working || run?.state === "running" ? "running" : ""}`}>
                {working || run?.state === "running" ? "LIVE" : "IDLE"}
              </span>
            </div>
            <button
              type="button"
              className="sidebar-close-btn"
              onClick={() => setAgentSidebarOpen(false)}
              aria-label="사이드바 닫기"
            >
              ×
            </button>
          </div>

          <div className="agent-pipeline-box">
            <div className="pipeline-tier">
              <div className={`agent-node ${getAgentStatus("orchestrator")}`}>
                <span className="node-dot" />
                <span>Orchestrator</span>
              </div>
            </div>
            <div className="pipeline-connector">↓</div>
            <div className="pipeline-tier multi">
              <div className={`agent-node ${getAgentStatus("tech")}`}>
                <span className="node-dot" />
                <span>Tech</span>
              </div>
              <div className={`agent-node ${getAgentStatus("finance")}`}>
                <span className="node-dot" />
                <span>Finance</span>
              </div>
              <div className={`agent-node ${getAgentStatus("career")}`}>
                <span className="node-dot" />
                <span>Career</span>
              </div>
            </div>
            <div className="pipeline-connector">↓</div>
            <div className="pipeline-tier">
              <div className={`agent-node ${getAgentStatus("analyst")}`}>
                <span className="node-dot" />
                <span>Analyst</span>
              </div>
            </div>
            <div className="pipeline-connector">↓</div>
            <div className="pipeline-tier">
              <div className={`agent-node ${getAgentStatus("curator")}`}>
                <span className="node-dot" />
                <span>Curator</span>
              </div>
            </div>
          </div>

          <div className="agent-stream-title">
            <span>Execution Trace</span>
            <small>{activity.length} events</small>
          </div>
          <div className="agent-stream-list">
            {activity.length > 0 ? (
              activity.map(ev => (
                <div key={ev.seq} className={`stream-item ${ev.outcome}`}>
                  <div className="stream-item-head">
                    <span className="activity-seq">#{ev.seq}</span>
                    <span className="activity-actor">[{ev.actor}]</span>
                    <span className="activity-tool">{ev.tool || ev.outcome}</span>
                    <span className="stream-time">{timeOnly(ev.occurred_at)}</span>
                  </div>
                  <p className="stream-reason">{ev.reason}</p>
                </div>
              ))
            ) : (
              <p className="activity-empty">
                아직 실행된 에이전트 기록이 없습니다. 브리핑을 생성하거나 Quick Brain에서 질의를 실행하면 에이전트 간 협업이 실시간으로 표시됩니다.
              </p>
            )}
            <div ref={activityEndRef} />
          </div>
        </aside>
      )}

      {quick !== "closed" && (
        <div
          className="spotlight-overlay"
          onMouseDown={event => {
            if (event.target === event.currentTarget) setQuick("closed");
          }}
        >
          <div className="spotlight-shell" role="dialog" aria-modal="true" aria-label="Quick Brain">
            <div className="spotlight-pill">
              <svg className="spotlight-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="11" cy="11" r="7" />
                <path d="M21 21l-4.35-4.35" />
              </svg>
              <input
                ref={input}
                value={question}
                onChange={event => setQuestion(event.target.value)}
                onKeyDown={event => {
                  if (event.key === "Enter") {
                    if (quick === "answer") setQuick("commands");
                    else research("recall");
                  }
                }}
                placeholder="Search or Ask"
              />
              <button
                type="button"
                className="spotlight-close-x"
                onClick={() => setQuick("closed")}
                aria-label="닫기"
              >
                ×
              </button>
            </div>

            {quick === "commands" ? (
              <div className="spotlight-card">
                <div className="spotlight-section-label">Actions</div>
                <button
                  type="button"
                  className="spotlight-row"
                  onClick={() => research("recall")}
                  disabled={working || !question.trim()}
                >
                  <div className="spotlight-row-left">
                    <svg className="spotlight-row-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                      <polyline points="14 2 14 8 20 8" />
                    </svg>
                    <span>Search Second Brain Knowledge</span>
                  </div>
                  <kbd className="spotlight-kbd">⌘1</kbd>
                </button>
                <button
                  type="button"
                  className="spotlight-row"
                  onClick={() => research("compare")}
                  disabled={working || !question.trim()}
                >
                  <div className="spotlight-row-left">
                    <svg className="spotlight-row-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                      <path d="M12 2L2 7l10 5 10-5-10-5z" />
                      <path d="M2 17l10 5 10-5" />
                      <path d="M2 12l10 5 10-5" />
                    </svg>
                    <span>Ask Intelligence Analyst</span>
                  </div>
                  <kbd className="spotlight-kbd">⌘2</kbd>
                </button>
                <button
                  type="button"
                  className="spotlight-row"
                  onClick={() => research("research")}
                  disabled={working || !question.trim()}
                >
                  <div className="spotlight-row-left">
                    <svg className="spotlight-row-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                      <circle cx="12" cy="12" r="10" />
                      <path d="M12 16v-4" />
                      <path d="M12 8h.01" />
                    </svg>
                    <span>{working ? "Orchestrating Agents…" : "Run Autonomous Research"}</span>
                  </div>
                  <kbd className="spotlight-kbd">⌘3</kbd>
                </button>

                <div className="spotlight-divider" />
                <div className="spotlight-section-label">
                  Second Brain Matches ({quickMatchingMemories.length})
                </div>
                <div className="spotlight-matches">
                  {quickMatchingMemories.slice(0, 4).map(item => (
                    <button
                      key={item.id}
                      type="button"
                      className="spotlight-row"
                      onClick={() => openMemory(item.id)}
                    >
                      <div className="spotlight-row-left">
                        <svg className="spotlight-row-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                          <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
                          <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
                        </svg>
                        <div className="memory-row-text">
                          <strong>{item.title}</strong>
                          <small className="topic-date-green">{dateLabel(item.saved_at)}</small>
                        </div>
                      </div>
                      <span className="spotlight-kbd">Open</span>
                    </button>
                  ))}
                  {quickMatchingMemories.length === 0 && (
                    <p className="spotlight-empty">일치하는 저장 기억이 없습니다. Enter를 눌러 검색하거나 ⌘3으로 조사를 실행하세요.</p>
                  )}
                </div>
              </div>
            ) : (
              <div className="spotlight-card spotlight-answer-card">
                <div className="answer-content">
                  <p className="run-status-line" role="status">
                    {run?.state || "running"} · {run?.result.decision || "processing"}
                    {run?.result.decision_reason ? ` · ${run.result.decision_reason}` : ""}
                    {run?.result.code === "storage_failed" && (
                      <button type="button" className="retry-inline-btn" onClick={retryStorage}>
                        저장 다시 시도
                      </button>
                    )}
                  </p>
                  <section className="recommendation">
                    <span className="goal-label">Analysis &amp; Recommendation</span>
                    <strong>{run?.result.recommendation || run?.result.analysis || "에이전트가 분석 중입니다…"}</strong>
                  </section>
                  <div className="answer-grid">
                    <div>
                      <span className="meta-label">Facts</span>
                      <p>{run?.result.facts?.join(" ") || "확인된 사실이 없습니다."}</p>
                    </div>
                    <div>
                      <span className="meta-label">Relevant Saved Knowledge</span>
                      <p>
                        {(run?.memory_refs || []).map(item => item.title).join(" · ") || "일치하는 저장 기억이 없습니다."}
                      </p>
                    </div>
                    <div>
                      <span className="meta-label">Trade-offs</span>
                      <p>{run?.result.trade_offs?.join(" · ") || "해당 없음"}</p>
                    </div>
                    <div>
                      <span className="meta-label">Uncertainty</span>
                      <p>{run?.result.uncertainties?.join(" · ") || "추가 불확실성이 없습니다."}</p>
                    </div>
                  </div>
                </div>
                <div className="answer-footer">
                  {run?.evidence_refs?.[0]?.url ? (
                    <a href={run.evidence_refs[0].url} target="_blank" rel="noreferrer">
                      원문 출처 열기 [Link]
                    </a>
                  ) : (
                    <span className="dim">연결된 외부 출처 없음</span>
                  )}
                  <button type="button" className="follow-up" onClick={() => setQuick("commands")}>
                    Back to Search
                  </button>
                  {run?.memory_refs?.[0]?.id && (
                    <button type="button" onClick={() => openMemory(run.memory_refs[0].id)}>
                      Open in Second Brain
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {showAuthModal && (
        <div
          className="overlay"
          onMouseDown={e => {
            if (e.target === e.currentTarget) setShowAuthModal(false);
          }}
        >
          <div className="answer-dialog auth-dialog" role="dialog" aria-modal="true" aria-label="계정 로그인">
            <div className="answer-head">
              <span>계정 로그인 및 세션 전환</span>
              <button onClick={() => setShowAuthModal(false)} aria-label="닫기">
                ×
              </button>
            </div>
            <div className="auth-modal-body">
              <p className="auth-desc">
                사용자 ID를 입력하여 로그인하면 해당 사용자의 수집 근거, 지식 기억 및 브리핑이 격리되어 관리됩니다.
              </p>
              {authError && <div className="auth-error-msg">{authError}</div>}
              <div className="auth-input-group">
                <label htmlFor="auth-username-input">사용자 ID (Username)</label>
                <input
                  id="auth-username-input"
                  autoFocus
                  type="text"
                  placeholder="예: alice, smoke-user, developer-1"
                  value={authUsername}
                  onChange={e => setAuthUsername(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === "Enter") handleLogin();
                  }}
                  disabled={authLoading}
                />
              </div>
              <div className="auth-quick-select">
                <small>빠른 계정 선택:</small>
                <div className="quick-user-chips">
                  {["smoke-user", "alice", "demo-user"].map(u => (
                    <button key={u} type="button" onClick={() => handleLogin(u)} disabled={authLoading}>
                      {u}
                    </button>
                  ))}
                </div>
              </div>
              <div className="auth-modal-actions">
                <button className="btn-cancel" onClick={() => setShowAuthModal(false)} disabled={authLoading}>
                  취소
                </button>
                <button
                  className="btn-submit"
                  onClick={() => handleLogin()}
                  disabled={authLoading || !authUsername.trim()}
                >
                  {authLoading ? "로그인 중…" : "로그인"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
