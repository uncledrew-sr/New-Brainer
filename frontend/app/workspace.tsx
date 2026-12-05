"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

type Section = "home" | "brain" | "sources" | "settings";
type DomainKey = "tech" | "finance" | "career";
type Memory = {
  id: string;
  title: string;
  summary: string;
  category?: string;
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
    message?: string;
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

const DOMAIN_OPTIONS: { key: DomainKey; label: string; desc: string }[] = [
  { key: "tech", label: "Tech", desc: "공식 SDK, GitHub 릴리스, 프레임워크 변경사항" },
  { key: "finance", label: "Finance", desc: "금융 시장 동향, 증권 API 및 거시경제 지표" },
  { key: "career", label: "Career", desc: "채용 공고, 커리어 전환 및 정책/지원사업" },
];

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api${path}`, { ...init, headers });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    if (data.detail?.run_id && (path.startsWith("/v1/runs") || path.startsWith("/v1/briefings/run"))) {
      return api<T>(`/v1/runs/${data.detail.run_id}`);
    }
    throw new Error(data.detail?.message || data.message || `요청 실패 (${response.status})`);
  }
  return response.json();
}

function formatSummary(raw: string): string {
  if (!raw) return "";
  return raw
    .replace(/Official published releases matching[\s\S]*/g, "")
    .replace(/^#{1,6}\s*/gm, "")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function formatTimestamp24(value?: string | null): string {
  const target = value ? new Date(value) : new Date();
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(target);
  const map = Object.fromEntries(parts.map(p => [p.type, p.value]));
  return `${map.year}.${map.month}.${map.day} ${map.hour}:${map.minute}`;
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
  const [goal, setGoal] = useState("");
  const [draftGoal, setDraftGoal] = useState("");
  const [domains, setDomains] = useState<DomainKey[]>(["tech"]);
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
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const opener = useRef<HTMLElement | null>(null);
  const input = useRef<HTMLInputElement | null>(null);
  const activityEndRef = useRef<HTMLDivElement | null>(null);
  const pendingRequest = useRef<{ question: string; key: string; body: string } | null>(null);
  const [briefingStatus, setBriefingStatus] = useState("not_run");
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null);
  const [memoryDetail, setMemoryDetail] = useState<Memory | null>(null);
  const [briefings, setBriefings] = useState<{ run_id: string; state: string; result: Run["result"] }[]>([]);

  const date = params.get("date") || new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Seoul" });

  const loadBriefings = useCallback(
    async (targetDate: string) => {
      try {
        const data = await api<{
          items: typeof briefings;
          saved_items?: typeof briefings;
          status: string;
          last_updated_at?: string | null;
        }>(`/v1/briefings?date=${targetDate}`);
        const approved =
          data.saved_items || data.items.filter(item => item.state === "succeeded" && item.result.decision === "saved");
        setBriefings(approved);
        setBriefingStatus(data.status);
        setLastUpdatedAt(data.last_updated_at || null);
        const latestRun = data.items[0];
        if (latestRun && !run) {
          api<Run & { activities: Activity[] }>(`/v1/runs/${latestRun.run_id}`)
            .then(detail => {
              setRun(detail);
              setActivity(detail.activities || []);
            })
            .catch(() => {});
        }
      } catch (error) {
        setNotice(error instanceof Error ? error.message : "브리핑을 불러오지 못했습니다.");
      }
    },
    [run],
  );

  const loadUserData = useCallback(() => {
    Promise.allSettled([
      api<{ goal: string; domains?: DomainKey[] }>("/v1/settings"),
      api<{ items: Memory[] }>("/v1/memories"),
      api<{ items: Source[] }>("/v1/sources"),
    ]).then(([settings, saved, connected]) => {
      if (settings.status === "fulfilled") {
        setGoal(settings.value.goal || "");
        setDraftGoal(settings.value.goal || "");
        if (settings.value.domains && settings.value.domains.length > 0) {
          setDomains(settings.value.domains);
        }
      }
      if (saved.status === "fulfilled") setMemories(saved.value.items);
      if (connected.status === "fulfilled") setSources(connected.value.items);
      if ([settings, saved, connected].some(r => r.status === "rejected")) {
        setNotice("일부 정보를 불러오지 못했습니다. API 상태를 확인해 주세요.");
      }
    });
  }, []);

  useEffect(() => {
    try {
      localStorage.removeItem("new-brainer-token");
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

  const pollRun = useCallback(async (runId: string) => {
    let current = await api<Run & { activities: Activity[] }>(`/v1/runs/${runId}`);
    setRun(current);
    setActivity(current.activities || []);
    while (current.state === "running") {
      await new Promise(resolve => setTimeout(resolve, 500));
      current = await api<Run & { activities: Activity[] }>(`/v1/runs/${runId}`);
      setRun(current);
      setActivity(current.activities || []);
    }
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
        setNotice(finished.result.message || "데일리 브리핑 생성에 실패했습니다. 우측 에이전트 활동을 확인해 주세요.");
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
        setNotice(finalRun.result.message || "실행을 완료하지 못했습니다. 우측 에이전트 활동 내역을 확인해 주세요.");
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

  async function saveSettings() {
    try {
      const nextDomains = domains.length > 0 ? domains : (["tech"] as DomainKey[]);
      const res = await api<{ goal: string; domains: DomainKey[] }>("/v1/settings", {
        method: "PATCH",
        body: JSON.stringify({ goal: draftGoal.trim(), domains: nextDomains }),
      });
      setGoal(res.goal);
      setDomains(res.domains);
      setNotice("관심 분야 및 개인 목표 설정이 저장되었습니다.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "설정 저장에 실패했습니다.");
    }
  }

  function toggleDomain(key: DomainKey) {
    setDomains(prev => {
      if (prev.includes(key)) {
        if (prev.length === 1) return prev;
        return prev.filter(d => d !== key);
      }
      return [...prev, key];
    });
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

  const activeCategory = params.get("category") || "";
  const visibleMemories = memories.filter(item => {
    const matchesCategory = !activeCategory || (item.category || "Tech & SDK") === activeCategory;
    const matchesQuery = `${item.title} ${item.summary}`.toLowerCase().includes(query.toLowerCase());
    return matchesCategory && matchesQuery;
  });
  const quickMatchingMemories = memories.filter(
    item => !question.trim() || `${item.title} ${item.summary}`.toLowerCase().includes(question.toLowerCase()),
  );

  const getAgentInfo = (
    actorName: string,
  ): { status: "active" | "done" | "inactive" | "failed" | "idle"; latestReason: string } => {
    const actorEvents = activity.filter(
      e => e.actor === actorName || (actorName === "orchestrator" && e.actor === "server"),
    );
    if (actorEvents.length === 0) {
      if ((actorName === "finance" || actorName === "career") && !domains.includes(actorName as DomainKey)) {
        return { status: "inactive", latestReason: "Settings에서 비활성화된 분야" };
      }
      if (actorName === "finance" || actorName === "career") {
        return { status: "idle", latestReason: "공식 출처 연동 대기 / 호출 대기" };
      }
      return { status: "idle", latestReason: "대기 중" };
    }
    const lastEvent = actorEvents[actorEvents.length - 1];
    if (lastEvent.outcome === "failed") {
      return { status: "failed", latestReason: lastEvent.reason };
    }
    if (lastEvent.outcome === "started" && (working || run?.state === "running")) {
      return { status: "active", latestReason: lastEvent.reason };
    }
    return { status: "done", latestReason: lastEvent.reason };
  };

  const domainAgents = [
    { key: "tech", name: "Tech", role: "SDK / GitHub" },
    { key: "finance", name: "Finance", role: "금융 / 시장" },
    { key: "career", name: "Career", role: "채용 / 정책" },
  ];

  const renderAgentCard = (key: string, name: string, role: string, compact = false) => {
    const info = getAgentInfo(key);
    return (
      <div key={key} className={`agent-node-card ${info.status} ${compact ? "compact" : ""}`}>
        <div className="agent-node-top">
          <div className="agent-node-title">
            <span className="node-dot" />
            <strong>{name}</strong>
          </div>
          <span className={`agent-status-pill ${info.status}`}>{info.status}</span>
        </div>
        <small className="agent-role-sub">{role}</small>
        <p className="agent-latest-reason" title={info.latestReason}>
          {info.latestReason}
        </p>
      </div>
    );
  };

  return (
    <div className={`app-shell ${agentSidebarOpen ? "with-agent-sidebar" : ""}`}>
      {mobileNavOpen && (
        <div
          className="mobile-nav-backdrop"
          onClick={() => setMobileNavOpen(false)}
          aria-hidden="true"
        />
      )}
      <aside className={`sidebar ${mobileNavOpen ? "mobile-open" : ""}`}>
        <div className="sidebar-top">
          <Link href="/" className="brand" onClick={() => setMobileNavOpen(false)}>
            <img className="figma-icon" src="/figma/4f126.svg" alt="" /> New Brainer
          </Link>
          <nav className="main-nav">
            {[
              ["/", "Home", "home"],
              ["/brain", "Second Brain", "brain"],
              ["/sources", "Sources", "sources"],
            ].map(([href, label, key]) => (
              <Link
                key={href}
                href={href}
                className={`nav-item ${section === key ? "active" : ""}`}
                onClick={() => setMobileNavOpen(false)}
              >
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
            <Link className="category" href="/brain" onClick={() => setMobileNavOpen(false)}>
              All Knowledge <em>{memories.length}</em>
            </Link>
            {["Tech & SDK", "AI & Career", "Finance"].map(label => (
              <Link
                key={label}
                className={`category ${activeCategory === label ? "active" : ""}`}
                href={`/brain?category=${encodeURIComponent(label)}`}
                onClick={() => setMobileNavOpen(false)}
              >
                {label}
              </Link>
            ))}
          </div>
        </div>
        <Link
          className={`settings-link ${section === "settings" ? "active" : ""}`}
          href="/settings"
          onClick={() => setMobileNavOpen(false)}
        >
          Settings
        </Link>
      </aside>

      <div className="workspace">
        <header className="topbar topbar-centered">
          <div className="topbar-left-slot">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setMobileNavOpen(!mobileNavOpen)}
              aria-label="메뉴 열기"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="18" height="18">
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </svg>
            </button>
          </div>
          <button className="quick-launch topbar-center-launch" onClick={openQuick}>
            <span>Search or Ask</span>
            <kbd>Cmd + K</kbd>
          </button>
          <div className="topbar-actions topbar-right">
            <button
              type="button"
              className="agent-toggle-btn"
              onClick={() => setAgentSidebarOpen(!agentSidebarOpen)}
              title="실시간 에이전트 활동 사이드바"
            >
              Agent View
            </button>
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
                  <div className="date-label">업데이트 시간 {formatTimestamp24(lastUpdatedAt)}</div>
                  <h1>Briefing</h1>
                </div>
                <button type="button" className="btn-ask-quick" onClick={triggerDailyBriefing} disabled={working}>
                  {working ? "수집 진행 중…" : "정보 수집 명령"}
                </button>
              </div>

              <div className="briefing-status-bar">
                <span className="topic-date-green">
                  {({
                    not_run: "실행 전 · 1시간 주기로 자동 수집되며 '정보 수집 명령'으로 즉시 실행할 수 있습니다",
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
                        {item.result.decision_reason && <p className="brief-reason">{item.result.decision_reason}</p>}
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
                    : "큐레이터가 승인·저장한 브리핑 지식이 없습니다. 상단의 '정보 수집 명령'을 눌러 실행해 보세요."}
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
                            <svg
                              className="spotlight-row-icon"
                              viewBox="0 0 24 24"
                              fill="none"
                              stroke="currentColor"
                              strokeWidth="1.8"
                            >
                              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                              <polyline points="14 2 14 8 20 8" />
                            </svg>
                            <div className="memory-row-text">
                              <span className="topic-date-green">
                                {item.category || "Tech & SDK"} · {dateLabel(item.saved_at)}
                              </span>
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
                        <span className="topic-date-green">
                          {memoryDetail.category || "Tech & SDK"} · {dateLabel(memoryDetail.saved_at)}
                        </span>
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
                        <p className="summary-paragraph">{formatSummary(memoryDetail.summary)}</p>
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
                                className="detail-source-link evidence-item-link"
                              >
                                <span>{e.title} [Link]</span>
                                <small className="source-url-sub">{e.url}</small>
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
                          Back to Briefing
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

          {section === "settings" && (
            <section className="updated-settings">
              <h1>Settings</h1>
              <div className="review-card">
                <h2>관심 분야 선택 (Domains)</h2>
                <p>Daily Briefing과 Orchestrator가 우선 탐색할 개인 관심 분야를 선택하세요.</p>
                <div className="domain-checkbox-grid">
                  {DOMAIN_OPTIONS.map(opt => {
                    const active = domains.includes(opt.key);
                    return (
                      <button
                        key={opt.key}
                        type="button"
                        className={`domain-chip ${active ? "selected" : ""}`}
                        onClick={() => toggleDomain(opt.key)}
                      >
                        <div className="domain-chip-head">
                          <strong>{opt.label}</strong>
                          <span>{active ? "Active" : "Off"}</span>
                        </div>
                        <small>{opt.desc}</small>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="review-card">
                <h2>개인 목표 및 세부 관심 키워드</h2>
                <p>선택한 분야(Tech, Finance, Career)에서 에이전트가 판단 기준으로 삼을 목표를 입력하세요.</p>
                <input
                  aria-label="개인 목표 및 관심 키워드"
                  placeholder="예: Vercel AI SDK 호환성, 토스증권 주요 종목 공시, AI 프로덕트 채용 동향"
                  value={draftGoal}
                  onChange={e => setDraftGoal(e.target.value)}
                />
                <small>현재 저장된 목표: {goal || "미설정"}</small>
              </div>

              <div className="review-actions">
                <button type="button" className="btn-ask-quick" onClick={saveSettings}>
                  분야 및 목표 저장
                </button>
              </div>
            </section>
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

          {run && (
            <div className="run-meta-bar">
              <span>Run #{run.run_id.slice(0, 8)}</span>
              <span className={`run-state-tag ${run.state}`}>{run.state}</span>
              <span>{run.result?.decision || "-"}</span>
            </div>
          )}

          <div className="agent-pipeline-box detailed">
            {renderAgentCard("orchestrator", "Orchestrator", "자율 판단 및 분야별 병렬 위임")}
            <div className="pipeline-branch-lines" aria-hidden="true">
              <span />
              <span />
              <span />
            </div>
            <div className="pipeline-domain-grid">
              {domainAgents.map(ag => renderAgentCard(ag.key, ag.name, ag.role, true))}
            </div>
            <div className="pipeline-merge-lines" aria-hidden="true">
              <span />
              <span />
              <span />
            </div>
            {renderAgentCard("analyst", "Intelligence Analyst", "수집 근거 종합 및 사실·트레이드오프 분석")}
            <div className="pipeline-connector">↓</div>
            {renderAgentCard("curator", "Knowledge Curator", "중복 검증 및 Second Brain 저장 판단")}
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
                실행된 에이전트 기록이 없습니다. 브리핑을 생성하거나 Quick Brain에서 질의를 실행하면 각 에이전트 상태와 단계별 로그가 표시됩니다.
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
                    else research();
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
                <div className="spotlight-section-label">
                  {question.trim()
                    ? `Second Brain Matches (${quickMatchingMemories.length})`
                    : `최신 조회 (${quickMatchingMemories.length})`}
                </div>
                <div className="spotlight-matches">
                  {quickMatchingMemories.slice(0, 5).map(item => (
                    <button key={item.id} type="button" className="spotlight-row" onClick={() => openMemory(item.id)}>
                      <div className="spotlight-row-left">
                        <svg
                          className="spotlight-row-icon"
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="1.8"
                        >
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
                    <p className="spotlight-empty">
                      일치하는 저장 기억이 없습니다. Enter를 눌러 에이전트에게 질문하거나 조사를 시작하세요.
                    </p>
                  )}
                </div>
                {question.trim() && (
                  <>
                    <div className="spotlight-divider" />
                    <button
                      type="button"
                      className="spotlight-row"
                      onClick={() => research()}
                      disabled={working}
                    >
                      <div className="spotlight-row-left">
                        <svg
                          className="spotlight-row-icon"
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="1.8"
                        >
                          <circle cx="11" cy="11" r="7" />
                          <path d="M21 21l-4.35-4.35" />
                        </svg>
                        <span>
                          {working ? "에이전트 실행 중…" : `"${question.trim()}" 에이전트에게 질의 및 조사`}
                        </span>
                      </div>
                      <kbd className="spotlight-kbd">Enter</kbd>
                    </button>
                  </>
                )}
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
                        {(run?.memory_refs || []).map(item => item.title).join(" · ") ||
                          "일치하는 저장 기억이 없습니다."}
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
    </div>
  );
}
