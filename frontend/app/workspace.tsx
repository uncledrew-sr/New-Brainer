"use client";

import Link from "next/link";
import ReviewPanel from "./review-panel";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

type Section = "home" | "sources" | "settings";
type Memory = { id: string; title: string; summary: string; saved_at: string; save_reason?: string; evidence?: { title: string; url: string; fetched_at: string }[] };
type Source = { id: string; name: string; domain: string; rights_state: string; enabled: boolean; last_success_at: string | null; last_error: string | null };
type Run = { run_id: string; state: string; result: { facts?: string[]; analysis?: string; recommendation?: string; trade_offs?: string[]; sample?: boolean; uncertainties?: string[]; decision?: string; decision_reason?: string; relevance?: string; code?: string; observation?: string; evidence_refs?: { title: string; url: string }[]; memory_refs?: { id: string; title: string }[] }; evidence_refs: { title: string; url: string }[]; memory_refs: { id: string; title: string }[]; activities?: Activity[] };
type Activity = { seq: number; actor: string; tool: string | null; outcome: string; reason: string };
type UserProfile = { user_id: string; goal: string; allow_save: boolean; timezone: string; is_authenticated?: boolean };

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

function dateLabel(value: string) {
  try {
    return new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(value));
  } catch {
    return value;
  }
}

function parseFact(rawText?: string) {
  if (!rawText) return { headline: "실행 결과", details: "" };
  const markdownSplit = rawText.indexOf("###");
  let headline = "";
  let details = "";
  if (markdownSplit > 0) {
    headline = rawText.slice(0, markdownSplit).trim();
    details = rawText.slice(markdownSplit).trim();
  } else {
    const firstNewline = rawText.indexOf("\n");
    if (firstNewline > 0) {
      headline = rawText.slice(0, firstNewline).trim();
      details = rawText.slice(firstNewline).trim();
    } else {
      headline = rawText.trim();
    }
  }
  headline = headline.replace(/^#+\s*/, "").trim();
  if (headline.length > 140) {
    const dotIdx = headline.indexOf(". ");
    if (dotIdx > 0) headline = headline.slice(0, dotIdx + 1);
  }
  if (details) {
    details = details
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/###?\s*/g, "\n• ")
      .trim();
  }
  return { headline, details };
}

function formatMemorySummary(rawText?: string): string {
  if (!rawText) return "기록된 요약 내용이 없습니다.";
  let text = rawText;

  const jsonMatch = text.indexOf("Official published releases matching observed package version:");
  if (jsonMatch >= 0) {
    const base = text.slice(0, jsonMatch).trim();
    const rest = text.slice(jsonMatch + "Official published releases matching observed package version:".length).trim();
    try {
      const releases = JSON.parse(rest);
      if (Array.isArray(releases) && releases.length > 0) {
        const rel = releases[0];
        const tag = rel.tag || "";
        const pub = rel.published_at ? rel.published_at.slice(0, 10) : "";
        const relSum = (rel.summary || "").trim();
        // Prevent duplicating patch notes if base already contains them
        if (relSum && !base.includes(relSum.slice(0, 30))) {
          text = `${base}\n\n• 공식 배포 릴리스 확인: ${tag} (${pub})\n${relSum}`;
        } else if (tag) {
          text = `${base}\n\n• 공식 배포 릴리스 확인: ${tag} (${pub})`;
        } else {
          text = base;
        }
      } else {
        text = base;
      }
    } catch {
      text = base;
    }
  }

  return text
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/###?\s*/g, "\n• ")
    .trim();
}

export default function Workspace({ section }: { section: Section }) {
  const router = useRouter();
  const params = useSearchParams();
  const [, startTransition] = useTransition();

  const [allowSave, setAllowSave] = useState(true);
  const [memories, setMemories] = useState<Memory[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [run, setRun] = useState<Run | null>(null);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [query, setQuery] = useState(params.get("q") || "");
  const [sourceQuery, setSourceQuery] = useState("");
  const [selected, setSelected] = useState(params.get("memory") || "");
  const [working, setWorking] = useState(false);
  const [currentRunId, setCurrentRunId] = useState<string | null>(null);
  const cancelController = useRef<AbortController | null>(null);
  const [agentStep, setAgentStep] = useState<number>(0);
  const [notice, setNotice] = useState("");
  const [showActivity, setShowActivity] = useState(false);
  const [showAgentSidebar, setShowAgentSidebar] = useState(false);
  const opener = useRef<HTMLElement | null>(null);
  const input = useRef<HTMLInputElement | null>(null);
  const pendingRequest = useRef<{ question: string; key: string; body: string } | null>(null);
  const [briefingStatus, setBriefingStatus] = useState("not_run");
  const [memoryDetail, setMemoryDetail] = useState<Memory | null>(null);
  const [briefings, setBriefings] = useState<{ run_id: string; state: string; result: Run["result"] & { sample?: boolean } }[]>([]);
  const [user, setUser] = useState<UserProfile | null>(null);

  // Quick Brain Modal state
  const [quickOpen, setQuickOpen] = useState(false);
  const [quickTab, setQuickTab] = useState<"explore" | "save" | "saved">("explore");
  const [question, setQuestion] = useState("Vercel AI SDK 7.1.1 변경점과 안정성 확인");

  // Direct Save Form state
  const [memTitle, setMemTitle] = useState("");
  const [memSummary, setMemSummary] = useState("");
  const [memReason, setMemReason] = useState("");
  const [memSourceUrl, setMemSourceUrl] = useState("");
  const [memSaving, setMemSaving] = useState(false);

  // Auth Modal state
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [authTab, setAuthTab] = useState<"signin" | "signup">("signin");
  const [authUsername, setAuthUsername] = useState("");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState("");

  const date = params.get("date") || new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Seoul" });

  const loadUserData = () => {
    api<UserProfile>("/v1/auth/me").then(me => setUser(me)).catch(() => setUser(null));
    Promise.allSettled([
      api<{ allow_save: boolean }>("/v1/settings"),
      api<{ items: Memory[] }>("/v1/memories"),
      api<{ items: Source[] }>("/v1/sources"),
    ]).then(([settings, saved, connected]) => {
      if (settings.status === "fulfilled") {
        setAllowSave(settings.value.allow_save);
      }
      if (saved.status === "fulfilled") {
        setMemories(saved.value.items || []);
        if (saved.value.items && saved.value.items.length > 0 && !selected) {
          setSelected(saved.value.items[0].id);
        }
      }
      if (connected.status === "fulfilled") setSources(connected.value.items || []);
      if ([settings, saved, connected].some(r => r.status === "rejected")) {
        setNotice("일부 정보를 불러오지 못했습니다. API 상태를 확인해 주세요.");
      }
    });
  };

  useEffect(() => {
    loadUserData();
  }, []);

  useEffect(() => {
    if (section !== "home") return;
    let active = true;
    api<{ items: typeof briefings; status: string }>(`/v1/briefings?date=${date}`).then(data => {
      if (active) {
        setBriefings(data.items.filter(item => !item.result.sample));
        setBriefingStatus(data.status);
      }
    }).catch(error => {
      if (active) setNotice(error.message);
    });
    return () => { active = false; };
  }, [section, date]);

  // Sync memory detail
  useEffect(() => {
    const idToLoad = selected || (memories.length > 0 ? memories[0].id : "");
    if (!idToLoad) {
      setMemoryDetail(null);
      return;
    }
    let active = true;
    api<Memory>(`/v1/memories/${encodeURIComponent(idToLoad)}`)
      .then(detail => { if (active) setMemoryDetail(detail); })
      .catch(() => {
        const found = memories.find(m => m.id === idToLoad);
        if (active && found) setMemoryDetail(found);
      });
    return () => { active = false; };
  }, [selected, memories]);

  // Global shortcut (Cmd+K)
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        opener.current = document.activeElement as HTMLElement;
        setQuickOpen(prev => !prev);
      }
      if (event.key === "Escape") setQuickOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (!quickOpen) {
      opener.current?.focus();
    } else {
      input.current?.focus();
    }
    document.body.style.overflow = quickOpen ? "hidden" : "";
    return () => { document.body.style.overflow = ""; };
  }, [quickOpen]);

  function openSavedMemory(id: string) {
    setSelected(id);
    setQuickTab("saved");
    setQuickOpen(true);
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
      const res = await api<{ user_id: string; token: string; allow_save: boolean }>("/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ username: target })
      });
      localStorage.setItem("new-brainer-token", res.token);
      setUser({ user_id: res.user_id, goal: "", allow_save: res.allow_save, timezone: "Asia/Seoul", is_authenticated: true });
      setAllowSave(res.allow_save);
      setShowAuthModal(false);
      setAuthUsername("");
      setNotice(`'${res.user_id}' 계정으로 로그인되었습니다.`);
      loadUserData();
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

  async function handleSignup() {
    const target = authUsername.trim();
    if (!target || target.length < 2) {
      setAuthError("사용자 ID를 2자 이상 입력해 주세요.");
      return;
    }
    setAuthLoading(true);
    setAuthError("");
    try {
      const res = await api<{ user_id: string; token: string; allow_save: boolean }>("/v1/auth/signup", {
        method: "POST",
        body: JSON.stringify({
          username: target,
          email: authEmail.trim() || undefined,
          password: authPassword || undefined
        })
      });
      localStorage.setItem("new-brainer-token", res.token);
      setUser({ user_id: res.user_id, goal: "", allow_save: res.allow_save, timezone: "Asia/Seoul", is_authenticated: true });
      setAllowSave(res.allow_save);
      setShowAuthModal(false);
      setAuthUsername("");
      setAuthEmail("");
      setAuthPassword("");
      setNotice(`'${res.user_id}' 계정으로 회원가입 및 로그인되었습니다.`);
      loadUserData();
    } catch (err: any) {
      setAuthError(err.message || "회원가입에 실패했습니다.");
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleGoogleLogin() {
    const demoGoogleUser = "google-user@example.com";
    setAuthLoading(true);
    setAuthError("");
    try {
      const res = await api<{ user_id: string; token: string; allow_save: boolean }>("/v1/auth/google", {
        method: "POST",
        body: JSON.stringify({ email: demoGoogleUser })
      });
      localStorage.setItem("new-brainer-token", res.token);
      setUser({ user_id: res.user_id, goal: "", allow_save: res.allow_save, timezone: "Asia/Seoul", is_authenticated: true });
      setShowAuthModal(false);
      setNotice(`Google 계정(${demoGoogleUser})으로 연결되었습니다.`);
      loadUserData();
    } catch (err: any) {
      setAuthError(err.message || "Google 로그인에 실패했습니다.");
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleLogout() {
    try {
      await api("/v1/auth/logout", { method: "POST" });
    } catch {}
    localStorage.removeItem("new-brainer-token");
    setUser(null);
    setNotice("로그아웃되었습니다.");
    loadUserData();
    api<{ items: typeof briefings; status: string }>(`/v1/briefings?date=${date}`).then(data => {
      setBriefings(data.items.filter(item => !item.result.sample));
      setBriefingStatus(data.status);
    });
  }

  async function cancelResearch() {
    if (cancelController.current) {
      cancelController.current.abort();
      cancelController.current = null;
    }
    const runIdToCancel = currentRunId || run?.run_id;
    if (runIdToCancel) {
      try {
        await api(`/v1/runs/${runIdToCancel}/cancel`, { method: "POST" });
        const refreshed = await api<Run>(`/v1/runs/${runIdToCancel}`);
        setRun(refreshed);
        setActivity(refreshed.activities || []);
      } catch (err) {
        console.error("Cancellation error:", err);
      }
    }
    setWorking(false);
    setAgentStep(0);
    setCurrentRunId(null);
    setNotice("조사가 사용자에 의해 중단되었습니다.");
  }

  async function research(intentOverride?: string) {
    if (working || !question.trim()) return;
    setWorking(true);
    setAgentStep(1);
    setNotice("");

    const controller = new AbortController();
    cancelController.current = controller;

    if (pendingRequest.current?.question !== question || intentOverride) {
      pendingRequest.current = {
        question,
        key: crypto.randomUUID(),
        body: JSON.stringify({
          question,
          parent_run_id: run?.run_id,
          async_mode: true,
          ...(intentOverride ? { intent: intentOverride } : {}),
        }),
      };
      sessionStorage.setItem("new-brainer-pending", JSON.stringify(pendingRequest.current));
    }

    try {
      setAgentStep(2);
      let runData = await api<Run>("/v1/runs", {
        method: "POST",
        headers: { "Idempotency-Key": pendingRequest.current.key },
        body: pendingRequest.current.body,
        signal: controller.signal,
      });

      setCurrentRunId(runData.run_id);
      setRun(runData);

      while (runData.state === "running" && !controller.signal.aborted) {
        await new Promise(r => setTimeout(r, 800));
        if (controller.signal.aborted) break;
        const polled = await api<Run & { activities: Activity[] }>(`/v1/runs/${runData.run_id}`, { signal: controller.signal });
        setRun(polled);
        setActivity(polled.activities);
        runData = polled;

        if (polled.activities.some(a => a.actor === "curator")) {
          setAgentStep(4);
        } else if (polled.activities.some(a => a.actor === "analyst")) {
          setAgentStep(3);
        } else if (polled.activities.some(a => a.actor === "tech")) {
          setAgentStep(2);
        }
      }

      setRun(runData);
      if (runData.state === "cancelled") {
        setNotice("조사가 중단되었습니다.");
      } else if (runData.state === "failed") {
        setNotice("실행을 완료하지 못했습니다. 활동과 오류를 확인하세요.");
      } else {
        sessionStorage.removeItem("new-brainer-pending");
        pendingRequest.current = null;
        loadUserData();
      }
    } catch (error: any) {
      if (error.name === "AbortError") {
        setNotice("조사가 중단되었습니다.");
      } else {
        setNotice(error.message);
      }
    } finally {
      setWorking(false);
      cancelController.current = null;
      setCurrentRunId(null);
    }
  }

  async function retryStorage() {
    if (!run?.run_id) return;
    try {
      const response = await api<Run>(`/v1/runs/${run.run_id}/retry`, { method: "POST" });
      setRun(response);
      loadUserData();
      setNotice("저장을 다시 완료했습니다.");
    } catch (error: any) {
      setNotice(error.message);
    }
  }

  async function triggerDailyBriefing() {
    if (working) return;
    setWorking(true);
    setNotice("새로운 변화를 조사하고 있습니다...");
    setAgentStep(1);

    const controller = new AbortController();
    cancelController.current = controller;

    try {
      setAgentStep(2);
      const res = await api<Run>("/v1/runs", {
        method: "POST",
        headers: { "Idempotency-Key": `daily-${date}-${crypto.randomUUID().slice(0, 8)}` },
        body: JSON.stringify({ question: `${date} 일일 브리핑`, async_mode: true }),
        signal: controller.signal,
      });

      setCurrentRunId(res.run_id);
      let runData = res;

      while (runData.state === "running" && !controller.signal.aborted) {
        await new Promise(r => setTimeout(r, 800));
        if (controller.signal.aborted) break;
        const polled = await api<Run & { activities: Activity[] }>(`/v1/runs/${runData.run_id}`, { signal: controller.signal });
        setRun(polled);
        setActivity(polled.activities);
        runData = polled;

        if (polled.activities.some(a => a.actor === "curator")) {
          setAgentStep(4);
        } else if (polled.activities.some(a => a.actor === "analyst")) {
          setAgentStep(3);
        } else if (polled.activities.some(a => a.actor === "tech")) {
          setAgentStep(2);
        }
      }

      const data = await api<{ items: typeof briefings; status: string }>(`/v1/briefings?date=${date}`);
      setBriefings(data.items.filter(item => !item.result.sample));
      setBriefingStatus(data.status);
      setNotice("브리핑 생성이 완료되었습니다.");
      loadUserData();
    } catch (err: any) {
      setNotice(err.message || "브리핑 생성에 실패했습니다.");
    } finally {
      setWorking(false);
      cancelController.current = null;
      setCurrentRunId(null);
      setTimeout(() => setAgentStep(0), 2000);
    }
  }

  async function handleCreateDirectMemory(e?: React.FormEvent) {
    if (e) e.preventDefault();
    if (!memTitle.trim() || !memSummary.trim()) {
      setNotice("지식 제목과 요약 내용을 모두 입력해 주세요.");
      return;
    }
    setMemSaving(true);
    try {
      const res = await api<Memory>("/v1/memories", {
        method: "POST",
        body: JSON.stringify({
          title: memTitle.trim(),
          summary: memSummary.trim(),
          save_reason: memReason.trim() || "사용자 직접 등록",
          source_url: memSourceUrl.trim() || undefined,
        }),
      });
      setMemories(prev => [res, ...prev]);
      setSelected(res.id);
      setMemoryDetail(res);
      setMemTitle("");
      setMemSummary("");
      setMemReason("");
      setMemSourceUrl("");
      setQuickTab("saved");
      setNotice("새 지식이 안전하게 저장되었습니다.");
    } catch (err: any) {
      setNotice(err.message || "지식 저장에 실패했습니다.");
    } finally {
      setMemSaving(false);
    }
  }

  async function exportMemories(format: "json" | "markdown") {
    try {
      const token = typeof window !== "undefined" ? localStorage.getItem("new-brainer-token") : null;
      const res = await fetch(`/api/v1/memories/export?format=${format}`, {
        headers: token ? { "Authorization": `Bearer ${token}` } : {},
        credentials: "include"
      });
      if (!res.ok) throw new Error("내보내기에 실패했습니다.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = format === "markdown" ? "new-brainer-memories.md" : "new-brainer-memories.json";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setNotice(`${format.toUpperCase()} 파일로 내보냈습니다.`);
    } catch (err: any) {
      setNotice(err.message || "내보내기 중 오류가 발생했습니다.");
    }
  }

  async function handleDeleteMemory(id: string) {
    if (!confirm("이 기억을 영구 삭제하시겠습니까?")) return;
    try {
      await api(`/v1/memories/${encodeURIComponent(id)}`, { method: "DELETE" });
      setMemories(prev => prev.filter(m => m.id !== id));
      if (selected === id) {
        const remaining = memories.filter(m => m.id !== id);
        setSelected(remaining.length > 0 ? remaining[0].id : "");
      }
      setMemoryDetail(null);
      setNotice("기억이 성공적으로 삭제되었습니다.");
    } catch (err: any) {
      setNotice(err.message || "기억 삭제 실패");
    }
  }

  async function setSave(value: boolean) {
    try {
      await api("/v1/settings", { method: "PATCH", body: JSON.stringify({ allow_save: value }) });
      setAllowSave(value);
      setNotice(`새 기억 저장 기능이 ${value ? "활성화" : "비활성화"}되었습니다.`);
    } catch (error) {
      setNotice(String(error));
    }
  }

  async function toggleSource(source: Source) {
    try {
      await api(`/v1/sources/${source.id}`, { method: "PATCH", body: JSON.stringify({ enabled: !source.enabled }) });
      setSources(sources.map(item => item.id === source.id ? { ...item, enabled: !item.enabled } : item));
      setNotice(`'${source.name}' 출처가 ${!source.enabled ? "활성화" : "비활성화"}되었습니다.`);
    } catch (error) {
      setNotice(String(error));
    }
  }

  const visibleMemories = memories.filter(item => `${item.title} ${item.summary}`.toLowerCase().includes(query.toLowerCase()));
  const currentDetail = memoryDetail || memories.find(item => item.id === selected) || visibleMemories[0];

  return (
    <div className="app-shell">
      <Link className="review-return" href="/review">전체 상태</Link>

      <aside className="sidebar">
        <div className="sidebar-top">
          <Link href="/" className="brand">
            <span className="brand-dot" /> New Brainer
          </Link>

          <nav className="main-nav">
            <Link href="/" className={`nav-item ${section === "home" ? "active" : ""}`}>
              <span className={`nav-icon-indicator ${section === "home" ? "active" : ""}`} />
              Home
            </Link>
            <Link href="/sources" className={`nav-item ${section === "sources" ? "active" : ""}`}>
              <span className={`nav-icon-indicator ${section === "sources" ? "active" : ""}`} />
              Sources
            </Link>
            <Link href="/settings" className={`nav-item ${section === "settings" ? "active" : ""}`}>
              <span className={`nav-icon-indicator ${section === "settings" ? "active" : ""}`} />
              Settings
            </Link>
          </nav>

          <div className="sidebar-action-box">
            <button
              type="button"
              className="sidebar-quick-btn primary"
              onClick={() => { setQuickTab("save"); setQuickOpen(true); }}
            >
              + Save Knowledge
            </button>
            <button
              type="button"
              className="sidebar-quick-btn"
              onClick={() => { setQuickTab("saved"); setQuickOpen(true); }}
            >
              Saved Knowledge ({memories.length})
            </button>
          </div>
        </div>

        <div className="sidebar-bottom">
          <div className="system-status-indicator">
            <span className="status-dot-green" />
            <span className="status-text">Cloud Engine Active</span>
          </div>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="topbar-search">
            <input
              placeholder={section === "sources" ? "Filter providers or domains..." : "Search saved knowledge (Cmd + K)..."}
              value={section === "sources" ? sourceQuery : query}
              onChange={event => section === "sources" ? setSourceQuery(event.target.value) : setQuery(event.target.value)}
              onKeyDown={event => {
                if (event.key === "Enter" && section !== "sources") {
                  setQuickTab("saved");
                  setQuickOpen(true);
                }
              }}
            />
          </div>

          <div className="topbar-actions">
            <button className="quick-launch" onClick={() => { setQuickTab("explore"); setQuickOpen(true); }}>
              <span>Quick Brain (Explore &amp; Save)...</span>
              <kbd>Cmd + K</kbd>
            </button>

            <button
              className={`agent-toggle-btn ${showAgentSidebar ? "active" : ""}`}
              onClick={() => setShowAgentSidebar(!showAgentSidebar)}
              title="Toggle Multi-Agent Pipeline"
            >
              <span className="agent-indicator-dot" />
              <span>Agent Pipeline</span>
            </button>

            {user?.is_authenticated ? (
              <div className="user-badge-group">
                <span className="user-pill" title={`인증 계정: ${user.user_id}`}>
                  {user.user_id}
                </span>
                <button className="auth-btn logout-btn" onClick={handleLogout}>Sign out</button>
              </div>
            ) : (
              <div className="auth-btn-group">
                <button className="auth-btn signin-btn" onClick={() => { setAuthTab("signin"); setShowAuthModal(true); }}>Sign in</button>
                <button className="auth-btn signup-btn" onClick={() => { setAuthTab("signup"); setShowAuthModal(true); }}>Sign up</button>
              </div>
            )}
          </div>
        </header>

        <div className="workspace-body">
          <main className="main-content">
            {params.get("state") && <ReviewPanel id={params.get("state")!} />}
            {notice && <p className="status-note" role="status">{notice}</p>}

            {section === "home" && (
              <>
                <div className="title-row">
                  <div>
                    <label className="date-label">브리핑 날짜 <input type="date" value={date} onChange={event => router.push(`/?date=${event.target.value}`)} /></label>
                    <h1>Daily Briefing</h1>
                  </div>
                </div>

                <div className="briefing-status-line">
                  <span className="status-badge">
                    {({ not_run: "조사 실행 전", running: "조사 진행 중", changes: "확인된 변화", no_change: "변화 없음", partial: "일부 결과 확인 (부분 성공)", insufficient: "근거 부족", failed: "조사 실패" } as Record<string, string>)[briefingStatus]}
                  </span>
                </div>

                <div className="brief-card-container">
                  {briefings.length ? (
                    briefings.map(item => {
                      const { headline, details } = parseFact(item.result.facts?.[0]);
                      return (
                        <article className="brief-card" key={item.run_id}>
                          <div className="brief-body">
                            <div className="brief-card-header">
                              <small className="brief-exec-tag">{item.state === "partial" ? "일부 출처 확인" : "실제 실행"} · {item.state}</small>
                              {item.result.observation === "first_observation" && <span className="observation-badge">최초 관측</span>}
                            </div>
                            <h2>{headline}</h2>
                            {details && (
                              <div className="brief-details-box">
                                <span className="details-label">릴리스 노트 및 세부 변경 사항</span>
                                <div className="brief-details-content">{details}</div>
                              </div>
                            )}
                            {item.result.analysis && (
                              <div className="brief-analysis-box">
                                <span className="analysis-label">분석 결과</span>
                                <p>{item.result.analysis}</p>
                              </div>
                            )}
                            {item.result.relevance && <p className="brief-relevance"><strong>분석 연관성:</strong> {item.result.relevance}</p>}
                            {item.result.decision_reason && <p className="brief-reason"><strong>판단 이유:</strong> {item.result.decision_reason}</p>}
                            {item.result.evidence_refs && item.result.evidence_refs.length > 0 && (
                              <div className="brief-evidence-links">
                                <span className="evidence-label">공식 출처 근거:</span>
                                {item.result.evidence_refs.map(ref => (
                                  <a key={ref.url} href={ref.url} target="_blank" rel="noreferrer" className="evidence-link">
                                    {ref.title} [Link]
                                  </a>
                                ))}
                              </div>
                            )}
                            {item.result.memory_refs && item.result.memory_refs.length > 0 && (
                              <div className="brief-memory-links">
                                <span className="evidence-label">Saved Knowledge:</span>
                                {item.result.memory_refs.map(ref => (
                                  <button key={ref.id} className="memory-chip" onClick={() => openSavedMemory(ref.id)}>
                                    {ref.title}
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
                        </article>
                      );
                    })
                  ) : (
                    <div className="empty-state">
                      <p>{briefingStatus === "no_change" ? "확인된 변화가 없습니다." : "선택한 날짜에 실행한 조사가 없습니다."}</p>
                      <button className="brief-trigger-btn" onClick={triggerDailyBriefing} disabled={working}>
                        {working ? "에이전트 조사 진행 중..." : "오늘 브리핑 지금 생성하기"}
                      </button>
                    </div>
                  )}
                </div>
              </>
            )}

            {section === "sources" && (
              <>
                <div className="section-heading">
                  <div>
                    <h1>Connected Sources</h1>
                    <p>공식 검증이 완료된 제공자만 브리핑과 지식 생성에 사용됩니다.</p>
                  </div>
                </div>
                <div className="source-grid">
                  {sources.filter(item => `${item.name} ${item.domain}`.toLowerCase().includes(sourceQuery.toLowerCase())).map(item => (
                    <article className="source-card" key={item.id}>
                      <div className="source-card-header">
                        <small className="source-domain">{item.domain}</small>
                        <span className={`rights-pill ${item.rights_state}`}>{item.rights_state}</span>
                      </div>
                      <h2>{item.name}</h2>
                      <p className="source-note">
                        {item.rights_state === "verified"
                          ? (item.enabled ? "사용 허용 (활성)" : "사용 일시 중지")
                          : (item.last_error || "공식 접근 및 라이선스 검증 전 비활성")}
                      </p>
                      <div className="source-actions">
                        <button
                          className={item.enabled ? "active-btn" : ""}
                          onClick={() => toggleSource(item)}
                          disabled={item.rights_state !== "verified"}
                        >
                          {item.enabled ? "연결 해제" : "연결 활성화"}
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
              </>
            )}

            {section === "settings" && (
              <section className="settings-stack">
                <div className="section-heading">
                  <div>
                    <h1>Settings</h1>
                    <p>시스템 권한, 데이터 보존 및 인증 계정을 관리합니다.</p>
                  </div>
                </div>

                <div className="review-card account-card">
                  <span className="eyebrow">계정 정보</span>
                  <div className="account-info-row">
                    <div>
                      <strong className="account-user-id">{user?.is_authenticated ? user.user_id : (user?.user_id || "demo-user (게스트)")}</strong>
                      <small className="session-status">{user?.is_authenticated ? "Active Session (ForeignKey Isolation)" : "Not Signed In (Public Demo Mode)"}</small>
                    </div>
                    <div className="account-actions">
                      {user?.is_authenticated ? (
                        <button onClick={handleLogout}>로그아웃</button>
                      ) : (
                        <button className="primary" onClick={() => { setAuthTab("signin"); setShowAuthModal(true); }}>로그인 / 계정 전환</button>
                      )}
                    </div>
                  </div>
                </div>

                <div className="review-card permissions">
                  <span className="eyebrow">저장 및 출처 권한</span>
                  <h2>자동 저장 및 출처 관리</h2>
                  <p>
                    검증된 새 기억 자동 저장: <strong>{allowSave ? "허용 (켜짐)" : "차단 (꺼짐)"}</strong>
                    <br />
                    Tech (공식 Vercel AI SDK): <strong>{sources[0]?.enabled ? "활성" : "비활성"}</strong>
                    <br />
                    Finance · 토스증권: 읽기 권한 및 이용권 확인 전 비활성
                    <br />
                    Career·Policy · 공공데이터 포털: 공식 출처 검증 전 비활성
                  </p>
                  <div className="review-actions" style={{ marginTop: "16px" }}>
                    <button onClick={() => setSave(!allowSave)}>{allowSave ? "새 기억 저장 끄기" : "새 기억 저장 켜기"}</button>
                    <button onClick={() => { const tech = sources[0]; if (tech) toggleSource(tech); }}>Tech 출처 {sources[0]?.enabled ? "끄기" : "켜기"}</button>
                  </div>
                </div>

                <div className="review-card">
                  <span className="eyebrow">지식 데이터 내보내기</span>
                  <h2>저장된 지식 백업</h2>
                  <p>현재 계정에 저장된 모든 지식 기억을 JSON 또는 Markdown 파일로 내보낼 수 있습니다.</p>
                  <div className="review-actions" style={{ marginTop: "16px" }}>
                    <button onClick={() => exportMemories("json")}>JSON 파일 다운로드</button>
                    <button onClick={() => exportMemories("markdown")}>Markdown 파일 다운로드</button>
                  </div>
                </div>

                <div className="review-actions">
                  <Link href="/review?state=T-data">데이터 스키마 상태</Link>
                  <Link href="/review?state=X-schedule">예약 브리핑 상태</Link>
                  <Link href="/review?state=Q-confirm">품질 검증 상태</Link>
                </div>
              </section>
            )}
          </main>

          {showAgentSidebar && (
            <aside className="agent-sidebar">
              <div className="agent-sidebar-header">
                <h2>Multi-Agent Pipeline</h2>
                <div className="agent-header-actions">
                  {working && (
                    <button className="agent-stop-btn" onClick={cancelResearch} title="Stop ongoing pipeline">
                      Stop Run
                    </button>
                  )}
                  <button className="close-btn" onClick={() => setShowAgentSidebar(false)} title="Close Sidebar">×</button>
                </div>
              </div>

              <div className="agent-pipeline-view">
                <div className={`agent-flow-step ${agentStep >= 1 ? "active" : ""}`}>
                  <div className="step-badge">1</div>
                  <div className="step-info">
                    <strong>Orchestrator Agent</strong>
                    <small>User Intent &amp; Routing</small>
                  </div>
                  <span className={`step-status-tag ${agentStep >= 1 ? "active" : ""}`}>
                    {agentStep >= 1 ? "RUNNING" : "READY"}
                  </span>
                </div>

                <div className="agent-subgroup">
                  <span className="subgroup-label">Domain Source Agents</span>
                  <div className={`agent-flow-step sub ${agentStep >= 2 ? "active" : ""}`}>
                    <div className="step-badge">2A</div>
                    <div className="step-info">
                      <strong>Tech Agent</strong>
                      <small>Official GitHub &amp; Package Releases</small>
                    </div>
                    <span className={`step-status-tag ${agentStep >= 2 ? "active" : "enabled"}`}>
                      {agentStep >= 2 ? "RUNNING" : "ACTIVE"}
                    </span>
                  </div>

                  <div className="agent-flow-step sub standby">
                    <div className="step-badge">2B</div>
                    <div className="step-info">
                      <strong>Finance Agent</strong>
                      <small>Market &amp; Regulatory Filings</small>
                    </div>
                    <span className="step-status-tag standby">STANDBY</span>
                  </div>

                  <div className="agent-flow-step sub standby">
                    <div className="step-badge">2C</div>
                    <div className="step-info">
                      <strong>Career &amp; Policy Agent</strong>
                      <small>Government Policy &amp; Job Data</small>
                    </div>
                    <span className="step-status-tag standby">STANDBY</span>
                  </div>
                </div>

                <div className={`agent-flow-step ${agentStep >= 3 ? "active" : ""}`}>
                  <div className="step-badge">3</div>
                  <div className="step-info">
                    <strong>Analyst Agent</strong>
                    <small>Fact Validation &amp; Trade-offs</small>
                  </div>
                  <span className={`step-status-tag ${agentStep >= 3 ? "active" : ""}`}>
                    {agentStep >= 3 ? "RUNNING" : "WAITING"}
                  </span>
                </div>

                <div className={`agent-flow-step ${agentStep >= 4 ? "active" : ""}`}>
                  <div className="step-badge">4</div>
                  <div className="step-info">
                    <strong>Curator Agent</strong>
                    <small>Second Brain Save &amp; Recall</small>
                  </div>
                  <span className={`step-status-tag ${agentStep >= 4 ? "active" : ""}`}>
                    {agentStep >= 4 ? "RUNNING" : "WAITING"}
                  </span>
                </div>
              </div>

              <div className="sidebar-activity-section">
                <h3>Live Agent Activity</h3>
                <div className="sidebar-activity-list">
                  {activity.length ? (
                    activity.map(event => (
                      <div key={event.seq} className="sidebar-activity-card">
                        <div className="card-top">
                          <span className="card-actor">{event.actor}</span>
                          <span className="card-seq">#{event.seq}</span>
                        </div>
                        <p className="card-action">{event.tool || event.outcome}</p>
                        <p className="card-reason">{event.reason}</p>
                      </div>
                    ))
                  ) : (
                    <div className="empty-activity">
                      <p>실행 대기 중입니다.</p>
                      <small>조사가 시작되면 에이전트의 단계별 도구 호출과 사유가 실시간으로 기록됩니다.</small>
                    </div>
                  )}
                </div>
              </div>
            </aside>
          )}
        </div>
      </div>

      {quickOpen && (
        <div
          className="overlay"
          onMouseDown={event => {
            if (event.target === event.currentTarget) setQuickOpen(false);
          }}
        >
          <div className="answer-dialog quick-brain-dialog" role="dialog" aria-modal="true" aria-label="Quick Brain">
            <div className="quick-brain-topbar">
              <div className="quick-brain-tabs">
                <button
                  type="button"
                  className={`quick-tab ${quickTab === "explore" ? "active" : ""}`}
                  onClick={() => setQuickTab("explore")}
                >
                  Explore &amp; Run
                </button>
                <button
                  type="button"
                  className={`quick-tab ${quickTab === "save" ? "active" : ""}`}
                  onClick={() => setQuickTab("save")}
                >
                  Save Knowledge
                </button>
                <button
                  type="button"
                  className={`quick-tab ${quickTab === "saved" ? "active" : ""}`}
                  onClick={() => setQuickTab("saved")}
                >
                  Saved Knowledge ({memories.length})
                </button>
              </div>
              <button className="quick-close-btn" onClick={() => setQuickOpen(false)} aria-label="닫기">
                ×
              </button>
            </div>

            <div className="quick-brain-body">
              {quickTab === "explore" && (
                <div className="explore-pane">
                  <div className="explore-input-row">
                    <input
                      ref={input}
                      type="text"
                      placeholder="질문 또는 조사할 기술 주제를 입력하세요 (예: Vercel AI SDK 7.1.1 변경점)"
                      value={question}
                      onChange={e => setQuestion(e.target.value)}
                      onKeyDown={e => { if (e.key === "Enter") research(); }}
                      disabled={working}
                    />
                    {working ? (
                      <button className="agent-stop-btn" onClick={cancelResearch}>
                        Stop Run
                      </button>
                    ) : (
                      <button className="agent-run-btn" onClick={() => research()} disabled={!question.trim()}>
                        Run Investigation
                      </button>
                    )}
                  </div>

                  {working && (
                    <div className="explore-progress">
                      <div className="spinner" />
                      <span>
                        에이전트가 공식 출처를 조회하고 분석 중입니다...
                        (단계: {agentStep === 2 ? "Tech 수집" : agentStep === 3 ? "Analyst 분석" : agentStep === 4 ? "Curator 판정" : "오케스트레이션"})
                      </span>
                    </div>
                  )}

                  {run && run.result ? (
                    <div className="explore-result">
                      <div className="result-status-row">
                        <span className="exec-badge">
                          실제 실행 · {run.state} · decision: {run.result.decision || "none"}
                        </span>
                        {run.result.code === "storage_failed" && (
                          <button className="retry-btn" onClick={retryStorage}>저장 다시 시도</button>
                        )}
                      </div>

                      {run.result.recommendation && (
                        <section className="recommendation-box">
                          <span className="box-label">Conditional Recommendation</span>
                          <strong>{run.result.recommendation}</strong>
                        </section>
                      )}

                      <div className="result-grid">
                        <div className="grid-cell">
                          <span className="cell-label">Facts</span>
                          <p>{run.result.facts?.join(" ") || "확인된 사실이 없습니다."}</p>
                        </div>
                        <div className="grid-cell">
                          <span className="cell-label">Relevant Saved Knowledge</span>
                          <p>
                            {run.memory_refs?.length ? (
                              run.memory_refs.map(m => (
                                <button
                                  key={m.id}
                                  type="button"
                                  className="chip-link"
                                  onClick={() => { setSelected(m.id); setQuickTab("saved"); }}
                                >
                                  {m.title}
                                </button>
                              ))
                            ) : (
                              "관련 기억이 없습니다."
                            )}
                          </p>
                        </div>
                        <div className="grid-cell">
                          <span className="cell-label">Trade-offs</span>
                          <p>{run.result.trade_offs?.join(" · ") || "확인된 비교 결과가 없습니다."}</p>
                        </div>
                        <div className="grid-cell">
                          <span className="cell-label">Uncertainty</span>
                          <p>{run.result.uncertainties?.join(" ") || "추가 불확실성이 없습니다."}</p>
                        </div>
                      </div>

                      <div className="activity-section">
                        <button
                          type="button"
                          className="activity-toggle-btn"
                          onClick={() => setShowActivity(!showActivity)}
                        >
                          <span>Agent Activity ({activity.length} events)</span>
                          <span>{showActivity ? "Hide" : "Show"}</span>
                        </button>
                        {showActivity && (
                          <div className="activity-list">
                            {activity.map(ev => (
                              <div key={ev.seq} className="activity-item">
                                <span className="ev-seq">#{ev.seq}</span>
                                <span className="ev-actor">{ev.actor}</span>
                                <span className="ev-outcome">{ev.tool || ev.outcome}</span>
                                <span className="ev-reason">{ev.reason}</span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>

                      {run.evidence_refs?.length ? (
                        <div className="evidence-footer">
                          <span className="label">공식 출처 근거:</span>
                          {run.evidence_refs.map(ref => (
                            <a key={ref.url} href={ref.url} target="_blank" rel="noreferrer" className="source-link">
                              {ref.title} [Link]
                            </a>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              )}

              {quickTab === "save" && (
                <form className="quick-save-form" onSubmit={handleCreateDirectMemory}>
                  <div className="form-group">
                    <label htmlFor="mem-title">지식 제목 (Title) *</label>
                    <input
                      id="mem-title"
                      type="text"
                      placeholder="예: Vercel AI SDK 7.1.1 v4 마이그레이션 주의사항"
                      value={memTitle}
                      onChange={e => setMemTitle(e.target.value)}
                      required
                    />
                  </div>

                  <div className="form-group">
                    <label htmlFor="mem-summary">지식 요약 및 핵심 내용 (Summary) *</label>
                    <textarea
                      id="mem-summary"
                      rows={5}
                      placeholder="저장할 핵심 지식, 주요 패치 내역, 또는 의사결정 요약을 입력하세요."
                      value={memSummary}
                      onChange={e => setMemSummary(e.target.value)}
                      required
                    />
                  </div>

                  <div className="form-row">
                    <div className="form-group">
                      <label htmlFor="mem-reason">저장 이유 (Reason for Saving)</label>
                      <input
                        id="mem-reason"
                        type="text"
                        placeholder="예: 프로덕션 배포 전 호환성 체크 필요"
                        value={memReason}
                        onChange={e => setMemReason(e.target.value)}
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="mem-source">참고 출처 URL (Source URL)</label>
                      <input
                        id="mem-source"
                        type="url"
                        placeholder="예: https://github.com/vercel/ai/releases"
                        value={memSourceUrl}
                        onChange={e => setMemSourceUrl(e.target.value)}
                      />
                    </div>
                  </div>

                  <div className="form-actions">
                    <button
                      type="submit"
                      className="save-submit-btn"
                      disabled={memSaving || !memTitle.trim() || !memSummary.trim()}
                    >
                      {memSaving ? "저장 중..." : "Save to Knowledge Base"}
                    </button>
                  </div>
                </form>
              )}

              {quickTab === "saved" && (
                <div className="saved-knowledge-pane">
                  <div className="saved-knowledge-topbar">
                    <div className="saved-knowledge-search">
                      <input
                        type="text"
                        placeholder="Filter saved knowledge..."
                        value={query}
                        onChange={e => setQuery(e.target.value)}
                      />
                      <small className="saved-count">저장된 기억 · {visibleMemories.length}건</small>
                    </div>
                    <div className="export-btn-group">
                      <button className="export-btn" onClick={() => exportMemories("json")}>JSON</button>
                      <button className="export-btn" onClick={() => exportMemories("markdown")}>Markdown</button>
                    </div>
                  </div>

                  <div className="saved-knowledge-split">
                    <div className="saved-knowledge-list">
                      {visibleMemories.length ? (
                        visibleMemories.map(item => (
                          <button
                            key={item.id}
                            type="button"
                            className={`saved-item-card ${(selected === item.id || (!selected && currentDetail?.id === item.id)) ? "selected" : ""}`}
                            onClick={() => setSelected(item.id)}
                          >
                            <div className="saved-card-meta">
                              <span className="topic-date">Tech &amp; SDK · {dateLabel(item.saved_at)}</span>
                            </div>
                            <h4 className="saved-card-title">{item.title}</h4>
                            <p className="saved-card-summary">{formatMemorySummary(item.summary)}</p>
                          </button>
                        ))
                      ) : (
                        <div className="empty-state">
                          <p>저장된 지식이 없습니다.</p>
                          <small>'Save Knowledge' 탭에서 새 지식을 직접 등록하거나 에이전트 조사를 실행하세요.</small>
                        </div>
                      )}
                    </div>

                    <div className="saved-knowledge-detail">
                      {currentDetail ? (
                        <article className="detail-view">
                          <div className="detail-header">
                            <span className="topic-date">Tech &amp; SDK · Saved {dateLabel(currentDetail.saved_at)}</span>
                            {currentDetail.evidence?.[0] && (
                              <a href={currentDetail.evidence[0].url} target="_blank" rel="noreferrer" className="source-link">
                                원문 보기 [Link]
                              </a>
                            )}
                          </div>
                          <h2 className="detail-title">{currentDetail.title}</h2>

                          <div className="detail-block">
                            <h3 className="block-title">Summary</h3>
                            <p className="block-content">{formatMemorySummary(currentDetail.summary)}</p>
                          </div>

                          <div className="detail-block">
                            <h3 className="block-title">Evidence &amp; Source</h3>
                            {currentDetail.evidence?.length ? (
                              currentDetail.evidence.map(e => (
                                <a href={e.url} key={e.url} target="_blank" rel="noreferrer" className="evidence-link">
                                  {e.title} [Link]
                                </a>
                              ))
                            ) : (
                              <p className="no-data">연결된 공식 출처 근거가 없습니다.</p>
                            )}
                          </div>

                          <div className="detail-block">
                            <h3 className="block-title">Reason for Saving</h3>
                            <p className="block-content">{currentDetail.save_reason || "저장 이유가 등록되지 않았습니다."}</p>
                          </div>

                          <div className="detail-actions">
                            <button
                              type="button"
                              className="delete-memory-btn"
                              onClick={() => handleDeleteMemory(currentDetail.id)}
                            >
                              Delete
                            </button>
                            <button
                              type="button"
                              className="action-btn"
                              onClick={() => {
                                setQuestion(`About: ${currentDetail.title}`);
                                setQuickTab("explore");
                              }}
                            >
                              Ask Quick Brain
                            </button>
                          </div>
                        </article>
                      ) : (
                        <div className="empty-state">목록에서 지식을 선택해 상세 내용을 확인하세요.</div>
                      )}
                    </div>
                  </div>
                </div>
              )}
            </div>

            <div className="quick-brain-footer">
              <span>Quick Brain Keyboard Navigation: <kbd>Esc</kbd> Close</span>
            </div>
          </div>
        </div>
      )}

      {showAuthModal && (
        <div className="overlay" onMouseDown={e => { if (e.target === e.currentTarget) setShowAuthModal(false); }}>
          <div className="answer-dialog auth-dialog" role="dialog" aria-modal="true" aria-label="계정 인증">
            <div className="answer-head">
              <span>{authTab === "signin" ? "Sign in (로그인)" : "Sign up (회원가입)"}</span>
              <button onClick={() => setShowAuthModal(false)} aria-label="닫기">×</button>
            </div>

            <div className="auth-modal-body">
              <div className="auth-tabs">
                <button
                  type="button"
                  className={`auth-tab ${authTab === "signin" ? "active" : ""}`}
                  onClick={() => { setAuthTab("signin"); setAuthError(""); }}
                >
                  Sign in
                </button>
                <button
                  type="button"
                  className={`auth-tab ${authTab === "signup" ? "active" : ""}`}
                  onClick={() => { setAuthTab("signup"); setAuthError(""); }}
                >
                  Sign up
                </button>
              </div>

              <button className="google-auth-btn" onClick={handleGoogleLogin} type="button" disabled={authLoading}>
                <svg className="google-icon" viewBox="0 0 24 24" width="18" height="18">
                  <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
                  <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
                  <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" />
                  <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" />
                </svg>
                <span>Continue with Google</span>
              </button>

              <div className="auth-divider">
                <span>or</span>
              </div>

              {authError && <div className="auth-error-msg">{authError}</div>}

              <div className="auth-input-group">
                <label htmlFor="auth-username-input">사용자 ID (Username) *</label>
                <input
                  id="auth-username-input"
                  autoFocus
                  type="text"
                  placeholder="예: alice, developer-1"
                  value={authUsername}
                  onChange={e => setAuthUsername(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === "Enter") {
                      authTab === "signin" ? handleLogin() : handleSignup();
                    }
                  }}
                  disabled={authLoading}
                />
              </div>

              {authTab === "signup" && (
                <>
                  <div className="auth-input-group">
                    <label htmlFor="auth-email-input">이메일 (Email, 선택사항)</label>
                    <input
                      id="auth-email-input"
                      type="email"
                      placeholder="user@example.com"
                      value={authEmail}
                      onChange={e => setAuthEmail(e.target.value)}
                      disabled={authLoading}
                    />
                  </div>
                  <div className="auth-input-group">
                    <label htmlFor="auth-password-input">비밀번호 (선택사항)</label>
                    <input
                      id="auth-password-input"
                      type="password"
                      placeholder="비밀번호"
                      value={authPassword}
                      onChange={e => setAuthPassword(e.target.value)}
                      disabled={authLoading}
                    />
                  </div>
                </>
              )}

              {authTab === "signin" && (
                <div className="auth-quick-select">
                  <small>빠른 계정 선택:</small>
                  <div className="quick-user-chips">
                    {["smoke-user", "alice", "developer-1"].map(u => (
                      <button key={u} type="button" onClick={() => handleLogin(u)} disabled={authLoading}>
                        {u}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="auth-modal-actions">
                <button className="btn-cancel" onClick={() => setShowAuthModal(false)} disabled={authLoading}>
                  취소
                </button>
                <button
                  className="btn-submit"
                  onClick={() => authTab === "signin" ? handleLogin() : handleSignup()}
                  disabled={authLoading || !authUsername.trim()}
                >
                  {authLoading ? "처리 중..." : (authTab === "signin" ? "Sign in" : "Sign up")}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
