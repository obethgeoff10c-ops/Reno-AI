"use client";

import { useEffect, useState } from "react";
import { Activity, AlertCircle, DollarSign, RefreshCw, Sparkles } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useToast } from "@/components/toast";
import { EmptyState, PageHead } from "@/components/ui";
import type { Agent } from "@/types";

type Tab = "insights" | "gaps" | "freshness" | "simulations" | "costs";

interface InsightItem {
  id: string;
  conversation_id: string;
  summary: string;
  intent: string;
  topics: string[];
  sentiment: string;
  qa_score: number;
  auto_tags: string[];
  analyzed_at: string;
}

interface InsightsSummary {
  total_analyzed: number;
  avg_qa_score: number;
  sentiments: Record<string, number>;
  top_intents: [string, number][];
}

interface GapItem {
  id: string;
  agent_id: string;
  question: string;
  cluster_label: string;
  status: string;
  suggested_answer: string;
  created_at: string;
}

interface FreshnessItem {
  id: string;
  agent_id: string;
  filename: string;
  source_url: string | null;
  content_hash: string | null;
  last_synced_at: string | null;
}

interface SimulationItem {
  id: string;
  name: string;
  persona: string;
  winner: string;
  results: {
    variant_a: { model: string; quality_score: number; avg_latency_ms: number; estimated_cost_usd: number };
    variant_b: { model: string; quality_score: number; avg_latency_ms: number; estimated_cost_usd: number };
  };
  created_at: string;
}

interface CostStatus {
  has_policy: boolean;
  status: string;
  spend_today_usd: number;
  spend_month_usd: number;
  daily_budget_usd: number | null;
  monthly_budget_usd: number | null;
  fallback_model: string;
  max_response_tokens: number;
}

export default function IntelligencePage() {
  const toast = useToast();
  const [tab, setTab] = useState<Tab>("insights");
  const [agents, setAgents] = useState<Agent[]>([]);
  const [insights, setInsights] = useState<InsightItem[]>([]);
  const [summary, setSummary] = useState<InsightsSummary | null>(null);
  const [gaps, setGaps] = useState<GapItem[]>([]);
  const [freshness, setFreshness] = useState<FreshnessItem[]>([]);
  const [simulations, setSimulations] = useState<SimulationItem[]>([]);
  const [costStatus, setCostStatus] = useState<CostStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [gapAnswers, setGapAnswers] = useState<Record<string, string>>({});

  const [simAgentId, setSimAgentId] = useState("");
  const [simName, setSimName] = useState("Prompt comparison");
  const [simPersona, setSimPersona] = useState("friendly");
  const [simPromptA, setSimPromptA] = useState("Answer using only verified sources and cite them.");
  const [simPromptB, setSimPromptB] = useState("Be concise, refuse unsupported claims, and escalate when unsure.");
  const [simModelA, setSimModelA] = useState("openai/gpt-4o-mini");
  const [simModelB, setSimModelB] = useState("openai/gpt-4o");

  const [dailyBudget, setDailyBudget] = useState("10");
  const [monthlyBudget, setMonthlyBudget] = useState("100");
  const [fallbackModel, setFallbackModel] = useState("openai/gpt-4o-mini");
  const [maxTokens, setMaxTokens] = useState("600");

  async function loadAll() {
    setLoading(true);
    try {
      const [ag, ins, sum, gp, fr, sim, cs] = await Promise.all([
        api<Agent[]>("/agents").catch(() => []),
        api<InsightItem[]>("/phase8/insights").catch(() => []),
        api<InsightsSummary>("/phase8/insights/summary").catch(() => null),
        api<GapItem[]>("/phase8/knowledge-gaps").catch(() => []),
        api<FreshnessItem[]>("/phase8/knowledge-freshness").catch(() => []),
        api<SimulationItem[]>("/phase8/simulations").catch(() => []),
        api<CostStatus>("/phase8/cost-policies/status").catch(() => null),
      ]);
      setAgents(ag);
      if (ag.length > 0 && !simAgentId) setSimAgentId(ag[0].id);
      setInsights(ins);
      setSummary(sum);
      setGaps(gp);
      setFreshness(fr);
      setSimulations(sim);
      setCostStatus(cs);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  async function approveGap(gapId: string) {
    const answer = (gapAnswers[gapId] || "").trim();
    if (!answer) {
      toast.error("Enter an answer before approving to Q&A");
      return;
    }
    try {
      await api(`/phase8/knowledge-gaps/${gapId}/approve`, {
        method: "POST",
        body: JSON.stringify({ answer }),
      });
      toast.success("Added to agent Q&A");
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function dismissGap(gapId: string) {
    try {
      await api(`/phase8/knowledge-gaps/${gapId}/dismiss`, { method: "POST" });
      toast.success("Knowledge gap dismissed");
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function checkFreshness(docId: string) {
    try {
      const res = await api<{ changed: boolean; reason?: string }>(`/phase8/knowledge-freshness/${docId}/check`, {
        method: "POST",
      });
      toast.success(res.changed ? "URL content changed and hash updated" : res.reason || "No changes detected");
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function runSimulation(e: React.FormEvent) {
    e.preventDefault();
    if (!simAgentId) return;
    try {
      await api("/phase8/simulations/run", {
        method: "POST",
        body: JSON.stringify({
          agent_id: simAgentId,
          name: simName,
          persona: simPersona,
          turns: 3,
          variant_a_prompt: simPromptA,
          variant_b_prompt: simPromptB,
          variant_a_model: simModelA,
          variant_b_model: simModelB,
        }),
      });
      toast.success("Simulation completed");
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function saveCostPolicy(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api("/phase8/cost-policies", {
        method: "POST",
        body: JSON.stringify({
          daily_budget_usd: Number(dailyBudget) || 10,
          monthly_budget_usd: Number(monthlyBudget) || 100,
          fallback_model: fallbackModel,
          max_response_tokens: Number(maxTokens) || 0,
          alert_threshold_pct: 80,
          is_active: true,
        }),
      });
      toast.success("Cost policy saved");
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  const openGaps = gaps.filter((g) => g.status === "open").length;

  return (
    <div className="page">
      <PageHead
        eyebrow="Intelligence"
        title="Quality, gaps & cost control"
        description="Monitor conversation QA scores, close knowledge gaps, verify URL freshness, run A/B simulations, and enforce spend caps."
      />

      <section className="metrics-grid">
        <article className="metric-card">
          <div className="metric-card-head">
            <small>Analyzed conversations</small>
            <span className="live-dot" />
          </div>
          <strong>{summary?.total_analyzed ?? 0}</strong>
          <p>Auto-summarized &amp; tagged</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head">
            <small>Average QA score</small>
            <span className="live-dot accent" />
          </div>
          <strong>{summary?.avg_qa_score ?? 0}%</strong>
          <p>Across evaluated replies</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head">
            <small>Open knowledge gaps</small>
          </div>
          <strong>{openGaps}</strong>
          <p>Ready for Q&amp;A approval</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head">
            <small>Month-to-date spend</small>
          </div>
          <strong>${costStatus?.spend_month_usd ?? 0}</strong>
          <p>Budget status: {costStatus?.status ?? "ok"}</p>
        </article>
      </section>

      <div className="tabs">
        <button type="button" className={tab === "insights" ? "active" : ""} onClick={() => setTab("insights")}>
          Conversation insights <span>{insights.length}</span>
        </button>
        <button type="button" className={tab === "gaps" ? "active" : ""} onClick={() => setTab("gaps")}>
          Knowledge gaps <span>{openGaps}</span>
        </button>
        <button type="button" className={tab === "freshness" ? "active" : ""} onClick={() => setTab("freshness")}>
          Knowledge freshness <span>{freshness.length}</span>
        </button>
        <button type="button" className={tab === "simulations" ? "active" : ""} onClick={() => setTab("simulations")}>
          Simulation &amp; A/B <span>{simulations.length}</span>
        </button>
        <button type="button" className={tab === "costs" ? "active" : ""} onClick={() => setTab("costs")}>
          Cost controller
        </button>
      </div>

      {loading && (
        <section className="panel" style={{ padding: 24 }}>
          <p style={{ color: "var(--muted)", margin: 0 }}>Loading intelligence workspace...</p>
        </section>
      )}

      {!loading && tab === "insights" && (
        <section className="table-shell">
          {insights.length === 0 ? (
            <EmptyState
              icon={<Sparkles size={18} strokeWidth={1.5} />}
              title="No conversation insights yet"
              description="Run insight analysis on a conversation to inspect intent, sentiment, and QA scores."
            />
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Summary</th>
                  <th>Intent</th>
                  <th>Sentiment</th>
                  <th>QA score</th>
                </tr>
              </thead>
              <tbody>
                {insights.map((ins) => (
                  <tr key={ins.id}>
                    <td style={{ color: "var(--ink)" }}>{ins.summary}</td>
                    <td>
                      <span className="pill">{ins.intent}</span>
                    </td>
                    <td>
                      <span
                        className="pill"
                        style={{
                          background:
                            ins.sentiment === "positive"
                              ? "var(--green-soft)"
                              : ins.sentiment === "frustrated"
                              ? "var(--red-soft)"
                              : "var(--amber-soft)",
                          color:
                            ins.sentiment === "positive"
                              ? "var(--green-text)"
                              : ins.sentiment === "frustrated"
                              ? "var(--red-text)"
                              : "var(--amber-text)",
                        }}
                      >
                        {ins.sentiment}
                      </span>
                    </td>
                    <td style={{ fontFamily: "var(--mono)", color: "var(--ink)" }}>{ins.qa_score}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {!loading && tab === "gaps" && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2 style={{ margin: 0, fontSize: 16 }}>Unanswered questions</h2>
              <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--muted)" }}>
                Approve an answer to add it directly to the agent&apos;s Q&amp;A knowledge.
              </p>
            </div>
          </div>
          {gaps.length === 0 ? (
            <EmptyState
              icon={<AlertCircle size={18} strokeWidth={1.5} />}
              title="No knowledge gaps recorded"
              description="Unanswered customer questions will appear here for one-click approval into agent Q&A."
            />
          ) : (
            <div className="documents-list">
              {gaps.map((g) => (
                <div key={g.id} className="document-row" style={{ flexDirection: "column", alignItems: "stretch", gap: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                    <div>
                      <strong>{g.question}</strong>
                      <p style={{ margin: "2px 0 0", fontSize: 12, color: "var(--muted)" }}>
                        Cluster: {g.cluster_label}
                      </p>
                    </div>
                    <span className="pill">{g.status}</span>
                  </div>
                  {g.status === "open" && (
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      <input
                        type="text"
                        value={gapAnswers[g.id] ?? ""}
                        onChange={(e) => setGapAnswers({ ...gapAnswers, [g.id]: e.target.value })}
                        placeholder="Approved answer to add to agent Q&A"
                        style={{ flex: 1, minWidth: 220 }}
                      />
                      <button type="button" className="button primary" onClick={() => void approveGap(g.id)}>
                        Approve to Q&amp;A
                      </button>
                      <button type="button" className="button ghost" onClick={() => void dismissGap(g.id)}>
                        Dismiss
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {!loading && tab === "freshness" && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2 style={{ margin: 0, fontSize: 16 }}>URL knowledge freshness</h2>
              <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--muted)" }}>
                Detect content changes via SHA-256 diffing before re-embedding.
              </p>
            </div>
          </div>
          {freshness.length === 0 ? (
            <EmptyState
              icon={<RefreshCw size={18} strokeWidth={1.5} />}
              title="No URL knowledge sources"
              description="Add a website URL on an agent's Knowledge tab to monitor content changes."
            />
          ) : (
            <div className="documents-list">
              {freshness.map((doc) => (
                <div key={doc.id} className="document-row">
                  <div>
                    <strong>{doc.filename}</strong>
                    <p style={{ margin: "2px 0 0", fontSize: 12, color: "var(--muted)" }}>
                      {doc.source_url} · Last synced: {doc.last_synced_at || "Never"}
                    </p>
                  </div>
                  <button type="button" className="button secondary" onClick={() => void checkFreshness(doc.id)}>
                    <RefreshCw size={14} strokeWidth={1.5} /> Check updates
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {!loading && tab === "simulations" && (
        <div className="two-column">
          <section className="panel" style={{ padding: 20 }}>
            <h2 style={{ margin: "0 0 12px", fontSize: 16 }}>Run persona A/B simulation</h2>
            <form onSubmit={runSimulation} style={{ display: "grid", gap: 12 }}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <select value={simAgentId} onChange={(e) => setSimAgentId(e.target.value)}>
                  {agents.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
                <select value={simPersona} onChange={(e) => setSimPersona(e.target.value)}>
                  <option value="friendly">Friendly customer</option>
                  <option value="angry">Angry escalation</option>
                  <option value="vague">Vague inquiry</option>
                  <option value="adversarial">Adversarial injection</option>
                </select>
              </div>
              <input value={simName} onChange={(e) => setSimName(e.target.value)} placeholder="Simulation name" />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div style={{ display: "grid", gap: 6 }}>
                  <small style={{ color: "var(--muted)" }}>Variant A</small>
                  <input value={simModelA} onChange={(e) => setSimModelA(e.target.value)} />
                  <textarea rows={3} value={simPromptA} onChange={(e) => setSimPromptA(e.target.value)} />
                </div>
                <div style={{ display: "grid", gap: 6 }}>
                  <small style={{ color: "var(--muted)" }}>Variant B</small>
                  <input value={simModelB} onChange={(e) => setSimModelB(e.target.value)} />
                  <textarea rows={3} value={simPromptB} onChange={(e) => setSimPromptB(e.target.value)} />
                </div>
              </div>
              <button type="submit" className="button primary">
                <Activity size={15} strokeWidth={1.5} /> Run simulation
              </button>
            </form>
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2 style={{ margin: 0, fontSize: 16 }}>Recent simulation runs</h2>
            </div>
            <div className="documents-list">
              {simulations.length === 0 ? (
                <p style={{ padding: 20, margin: 0, fontSize: 13, color: "var(--muted)" }}>
                  No simulations run yet.
                </p>
              ) : (
                simulations.map((s) => (
                  <div key={s.id} className="document-row" style={{ flexDirection: "column", alignItems: "stretch", gap: 6 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <strong>{s.name}</strong>
                      <span className="pill">Winner: {s.winner.toUpperCase()}</span>
                    </div>
                    <p style={{ margin: 0, fontSize: 12, color: "var(--muted)", fontFamily: "var(--mono)" }}>
                      A: {s.results.variant_a?.quality_score}% · B: {s.results.variant_b?.quality_score}% ({s.persona})
                    </p>
                  </div>
                ))
              )}
            </div>
          </section>
        </div>
      )}

      {!loading && tab === "costs" && (
        <div className="two-column">
          <section className="panel" style={{ padding: 20 }}>
            <h2 style={{ margin: "0 0 12px", fontSize: 16 }}>Current spend status</h2>
            <div style={{ display: "grid", gap: 8, fontSize: 14 }}>
              <div>
                Status: <span className="pill">{costStatus?.status ?? "ok"}</span>
              </div>
              <p style={{ margin: 0, fontFamily: "var(--mono)", color: "var(--muted)" }}>
                Today: ${costStatus?.spend_today_usd ?? 0} / ${costStatus?.daily_budget_usd ?? "∞"}
              </p>
              <p style={{ margin: 0, fontFamily: "var(--mono)", color: "var(--muted)" }}>
                Month: ${costStatus?.spend_month_usd ?? 0} / ${costStatus?.monthly_budget_usd ?? "∞"}
              </p>
            </div>
          </section>

          <section className="panel" style={{ padding: 20 }}>
            <h2 style={{ margin: "0 0 12px", fontSize: 16 }}>Agency cost policy</h2>
            <form onSubmit={saveCostPolicy} style={{ display: "grid", gap: 12 }}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div>
                  <label style={{ fontSize: 12, color: "var(--muted)" }}>Daily budget (USD)</label>
                  <input type="number" step="0.5" value={dailyBudget} onChange={(e) => setDailyBudget(e.target.value)} />
                </div>
                <div>
                  <label style={{ fontSize: 12, color: "var(--muted)" }}>Monthly budget (USD)</label>
                  <input type="number" step="1" value={monthlyBudget} onChange={(e) => setMonthlyBudget(e.target.value)} />
                </div>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div>
                  <label style={{ fontSize: 12, color: "var(--muted)" }}>Fallback model</label>
                  <input value={fallbackModel} onChange={(e) => setFallbackModel(e.target.value)} />
                </div>
                <div>
                  <label style={{ fontSize: 12, color: "var(--muted)" }}>Max response tokens</label>
                  <input type="number" value={maxTokens} onChange={(e) => setMaxTokens(e.target.value)} />
                </div>
              </div>
              <button type="submit" className="button primary">
                <DollarSign size={15} strokeWidth={1.5} /> Save cost policy
              </button>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
