"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, BarChart3, Bot, Check, Cpu, Inbox, MessagesSquare, Phone, Plug, Plus, UserRound, X } from "lucide-react";
import { api } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { businessLabel, useIndustries } from "@/lib/industries";
import { PageHead, StatusBadge } from "@/components/ui";
import { TimeChart } from "@/components/reports/time-chart";
import { ListRowsSkeleton, PanelSkeleton, Skeleton } from "@/components/skeleton";
import type { Agent, AgentSummary, Conversation, Provider } from "@/types";

type Dashboard = { clients: number; active_clients: number; agents: number; active_agents: number; conversations: number; channels: number; connected_channels: number; recent_agents: AgentSummary[] };
type DailyPoint = { date: string; count: number };
type TopAgent = { id: string; name: string; conversations: number };
type ModelUsage = { model: string; input_tokens: number; output_tokens: number };
type Metrics = { messages: number; human_conversations: number; by_channel: Record<string, number>; daily_conversations: DailyPoint[]; top_agents: TopAgent[]; tokens_in: number; tokens_out: number; usage_by_model: ModelUsage[] };

const STEPS_HIDDEN_KEY = "renoai.home.nextStepsHidden";

export default function HomePage() {
  const { t, lang } = useLanguage();
  const catalog = useIndustries();
  const [data, setData] = useState<Dashboard | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [range, setRange] = useState(14);
  const [modelConnected, setModelConnected] = useState(false);
  const [loadedCore, setLoadedCore] = useState(false);
  const [loadedMetrics, setLoadedMetrics] = useState(false);
  // The first-steps card can be hidden for good; the choice lives in this
  // browser. Unknown until read, so the card never flashes before hiding.
  const [stepsHidden, setStepsHidden] = useState<boolean | null>(null);
  useEffect(() => {
    try { setStepsHidden(window.localStorage.getItem(STEPS_HIDDEN_KEY) === "1"); } catch { setStepsHidden(false); }
  }, []);
  function hideSteps() {
    setStepsHidden(true);
    try { window.localStorage.setItem(STEPS_HIDDEN_KEY, "1"); } catch { /* hidden for this visit only */ }
  }
  useEffect(() => { Promise.all([api<Dashboard>("/dashboard"), api<Agent[]>("/agents"), api<Conversation[]>("/conversations"), api<Provider[]>("/providers")]).then(([d, a, x, p]) => { setData(d); setAgents(a); setConversations(x); setModelConnected(p.some((item) => item.configured)); }).catch(() => {}).finally(() => setLoadedCore(true)); }, []);
  useEffect(() => { setLoadedMetrics(false); api<Metrics>(`/dashboard/metrics?days=${range}`).then(setMetrics).catch(() => {}).finally(() => setLoadedMetrics(true)); }, [range]);

  const locale = lang === "es" ? "es" : "en";
  const trend = metrics?.daily_conversations ?? [];
  const usage = metrics?.usage_by_model ?? [];
  const maxUsage = Math.max(1, ...usage.map((u) => u.input_tokens + u.output_tokens));
  const dayLabel = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString(locale, { day: "numeric", month: "short" });
  const activeClients = data?.active_clients ?? 0;
  const activeAgents = agents.filter((item) => item.is_active).length;
  const connectedChannels = data?.connected_channels ?? 0;

  return (
    <div className="page">
      <PageHead eyebrow={t("home.head.eyebrow")} title={t("home.head.title")} description={t("home.head.description")} action={<label className="range-select"><select value={range} onChange={(e) => setRange(Number(e.target.value))}>{[7, 14, 30, 90].map((n) => <option key={n} value={n}>{t("home.range.days", { count: n })}</option>)}</select></label>} />
      {stepsHidden === false && <section className="panel next-steps home-next-steps">
        <div className="panel-head"><div><h3>{t("home.nextSteps.title")}</h3><p>{t("home.nextSteps.subtitle")}</p></div><button type="button" className="icon-button steps-dismiss" onClick={hideSteps} title={t("home.nextSteps.dismiss")} aria-label={t("home.nextSteps.dismiss")}><X size={16} strokeWidth={1.5} /></button></div>
        <ol><li className={loadedCore && data?.clients ? "done" : ""}>{loadedCore ? <span>{data?.clients ? <Check size={14} strokeWidth={2} /> : "1"}</span> : <span><Skeleton style={{ width: 16, height: 16, borderRadius: 999 }} /></span>}<div><strong>{t("home.nextSteps.step1Title")}</strong><small>{t("home.nextSteps.step1Desc")}</small></div></li><li className={loadedCore && data?.agents ? "done" : ""}>{loadedCore ? <span>{data?.agents ? <Check size={14} strokeWidth={2} /> : "2"}</span> : <span><Skeleton style={{ width: 16, height: 16, borderRadius: 999 }} /></span>}<div><strong>{t("home.nextSteps.step2Title")}</strong><small>{t("home.nextSteps.step2Desc")}</small></div></li><li className={loadedCore && modelConnected ? "done" : ""}>{loadedCore ? <span>{modelConnected ? <Check size={14} strokeWidth={2} /> : "3"}</span> : <span><Skeleton style={{ width: 16, height: 16, borderRadius: 999 }} /></span>}<div><strong>{t("home.nextSteps.step3Title")}</strong><small>{t("home.nextSteps.step3Desc")}</small></div></li></ol>
      </section>}
      <section className="quick-actions-grid">
        <Link href="/agents/new" className="quick-action-card">
          <span><Plus size={16} strokeWidth={1.5} /></span>
          <div><strong>{t("home.quick.newAgent")}</strong><small>{t("home.quick.newAgentDesc")}</small></div>
        </Link>
        <Link href="/inbox" className="quick-action-card">
          <span><Inbox size={16} strokeWidth={1.5} /></span>
          <div><strong>{t("home.quick.conversations")}</strong><small>{t("home.quick.conversationsDesc")}</small></div>
        </Link>
        <Link href="/integrations" className="quick-action-card">
          <span><Plug size={16} strokeWidth={1.5} /></span>
          <div><strong>{t("home.quick.integrations")}</strong><small>{t("home.quick.integrationsDesc")}</small></div>
        </Link>
        <Link href="/reports" className="quick-action-card">
          <span><BarChart3 size={16} strokeWidth={1.5} /></span>
          <div><strong>{t("home.quick.analytics")}</strong><small>{t("home.quick.analyticsDesc")}</small></div>
        </Link>
      </section>
      <section className="metrics-grid">
        <article className="metric-card tilt-card"><div className="metric-card-head"><small>{t("home.metrics.agents")}</small><span className={`live-dot${activeAgents > 0 ? "" : " idle"}`} aria-hidden="true" /></div><strong>{loadedCore ? (agents.length || data?.agents || "—") : <Skeleton className="sk-line" style={{ width: 52, height: 28 }} />}</strong><p>{t("home.metrics.agentsActive", { count: activeAgents })}</p></article>
        <article className="metric-card tilt-card"><div className="metric-card-head"><small>{t("home.metrics.conversations")}</small><span className="live-dot accent" aria-hidden="true" /></div><strong>{loadedCore ? conversations.length.toLocaleString(locale) : <Skeleton className="sk-line" style={{ width: 52, height: 28 }} />}</strong><p>{t("home.metrics.conversationsCaption")}</p></article>
        <article className="metric-card tilt-card"><div className="metric-card-head"><small>{t("home.metrics.clients")}</small><span className={`live-dot${activeClients > 0 ? "" : " idle"}`} aria-hidden="true" /></div><strong>{loadedCore ? (data?.clients ?? "—") : <Skeleton className="sk-line" style={{ width: 52, height: 28 }} />}</strong><p>{t("home.metrics.clientsActive", { count: activeClients })}</p></article>
        <article className="metric-card tilt-card"><div className="metric-card-head"><small>{t("home.metrics.channels")}</small><span className={`live-dot${connectedChannels > 0 ? "" : " idle"}`} aria-hidden="true" /></div><strong>{loadedCore ? (data?.channels ?? "—") : <Skeleton className="sk-line" style={{ width: 52, height: 28 }} />}</strong><p>{t("home.metrics.channelsConnected", { count: connectedChannels })}</p></article>
      </section>
      <section className="dashboard-row">
        <div className="panel trend-panel">
          <div className="panel-head"><div><h3>{t("home.activity.title")}</h3><p>{t("home.activity.subtitle", { count: range })}</p></div>
            <div className="trend-stats"><span><MessagesSquare size={14} strokeWidth={1.5} /> {(metrics?.messages ?? 0).toLocaleString(locale)} · {t("home.activity.messages")}</span><span><UserRound size={14} strokeWidth={1.5} /> {(metrics?.human_conversations ?? 0).toLocaleString(locale)} · {t("home.activity.humanHandled")}</span></div>
          </div>
          {!loadedMetrics ? <PanelSkeleton rows={3} slim /> : trend.some((p) => p.count > 0) ? (
            <div className="trend-panel-body">
              <TimeChart
                ariaLabel={t("home.activity.title")}
                format={(v) => v.toLocaleString(locale)}
                points={trend.map((p) => ({ key: p.date, label: dayLabel(p.date), values: [p.count] }))}
                series={[{ name: t("home.metrics.conversations"), color: "var(--accent)" }]}
              />
            </div>
          ) : <div className="inline-empty slim"><MessagesSquare size={20} strokeWidth={1.5} /><div><strong>{t("home.activity.empty")}</strong></div></div>}
        </div>
        <div className="panel">
          <div className="panel-head"><div><h3>{t("home.topAgents.title")}</h3><p>{t("home.topAgents.subtitle")}</p></div></div>
          {!loadedMetrics ? <PanelSkeleton rows={3} /> : metrics?.top_agents.length ? <div className="rank-list">{metrics.top_agents.map((agent, index) => <Link href={`/agents/${agent.id}`} key={agent.id} className="rank-row"><span className="rank-num">{index + 1}</span><span className="agent-avatar"><Bot size={16} strokeWidth={1.5} /></span><strong>{agent.name}</strong><span className="rank-count">{t("home.topAgents.conversations", { count: agent.conversations })}</span></Link>)}</div> : <div className="inline-empty slim"><Bot size={20} strokeWidth={1.5} /><div><strong>{t("home.topAgents.empty")}</strong></div></div>}
        </div>
      </section>
      <section className="panel">
        <div className="panel-head"><div><h3>{t("home.usage.title")}</h3><p>{t("home.usage.subtitle")}</p></div>
          <div className="trend-stats"><span>↓ {(metrics?.tokens_in ?? 0).toLocaleString(locale)} {t("home.usage.in")}</span><span>↑ {(metrics?.tokens_out ?? 0).toLocaleString(locale)} {t("home.usage.out")}</span></div>
        </div>
        {!loadedMetrics ? <PanelSkeleton rows={3} /> : usage.length ? <div className="usage-list">{usage.map((item) => { const total = item.input_tokens + item.output_tokens; return <div className="usage-row" key={item.model}><strong>{item.model}</strong><div className="usage-track"><div className="usage-fill" style={{ width: `${Math.round((total / maxUsage) * 100)}%` }} /></div><span className="usage-count">{total.toLocaleString(locale)} tok</span></div>; })}</div> : <div className="inline-empty slim"><Cpu size={20} strokeWidth={1.5} /><div><strong>{t("home.usage.empty")}</strong></div></div>}
      </section>
      <section className="panel">
        <div className="panel-head"><div><h3>{t("home.recentAgents.title")}</h3><p>{t("home.recentAgents.subtitle")}</p></div><Link href="/agents" className="text-link">{t("home.recentAgents.viewAll")} <ArrowRight size={16} strokeWidth={1.5} /></Link></div>
        {!loadedCore ? <ListRowsSkeleton rows={4} /> : agents.length ? <div className="compact-list">{agents.slice(0, 5).map((agent) => <Link href={`/agents/${agent.id}`} key={agent.id} className="compact-row"><span className="agent-avatar">{agent.kind === "voice" ? <Phone size={16} strokeWidth={1.5} /> : <Bot size={16} strokeWidth={1.5} />}</span><div><strong>{agent.name}</strong><small>{agent.client.name}{businessLabel(catalog, agent.client, lang) ? ` · ${businessLabel(catalog, agent.client, lang)}` : ""}</small></div><StatusBadge active={agent.is_active} /><ArrowRight size={16} strokeWidth={1.5} /></Link>)}</div> : <div className="inline-empty"><Bot size={20} strokeWidth={1.5} /><div><strong>{t("home.recentAgents.emptyTitle")}</strong><span>{t("home.recentAgents.emptyDesc")}</span></div></div>}
      </section>
    </div>
  );
}
