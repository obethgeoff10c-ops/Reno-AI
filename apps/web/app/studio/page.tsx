"use client";

import { useEffect, useState } from "react";
import { BarChart3, Bot, Clock, GitBranch, MessageSquare, Plus, Sparkles, TrendingUp } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useToast } from "@/components/toast";
import { EmptyState, PageHead } from "@/components/ui";
import type { Agent, Client } from "@/types";

type Tab = "copilot" | "flow" | "ask" | "timeline" | "autonomous" | "predictive" | "widget";

interface FlowNode {
  id: string;
  type: string;
  label: string;
  instruction: string;
}

interface FlowEdge {
  source: string;
  target: string;
}

interface CopilotDraft {
  name: string;
  greeting: string;
  system_prompt: string;
  booking_enabled: boolean;
  commerce_enabled: boolean;
  languages: string[];
  starter_qa: { question: string; answer: string }[];
  assumptions: string[];
}

interface AskDataResult {
  answer: string;
  metric: string;
  series: { label: string; value: number }[];
}

interface TimelineResult {
  contact: {
    id: string;
    name: string;
    phone: string | null;
    email: string | null;
    pipeline_stage: string;
    consent_status: string;
  };
  events: { kind: string; title: string; timestamp: string }[];
}

const cardStyle = {
  background: "var(--surface)",
  borderColor: "var(--line)",
};

const inputStyle = {
  background: "var(--surface-2)",
  borderColor: "var(--line)",
  color: "var(--ink)",
};

export default function StudioPage() {
  const toast = useToast();
  const [tab, setTab] = useState<Tab>("copilot");
  const [agents, setAgents] = useState<Agent[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [selectedClientId, setSelectedClientId] = useState("");
  const [selectedAgentId, setSelectedAgentId] = useState("");

  // Copilot
  const [brief, setBrief] = useState("Dental clinic in Chennai, books appointments, speaks Tamil and English");
  const [draft, setDraft] = useState<CopilotDraft | null>(null);

  // Visual Flow
  const [nodes, setNodes] = useState<FlowNode[]>([]);
  const [edges, setEdges] = useState<FlowEdge[]>([]);
  const [compiledPrompt, setCompiledPrompt] = useState("");
  const [flowWarnings, setFlowWarnings] = useState<string[]>([]);
  const [newNodeLabel, setNewNodeLabel] = useState("");

  // Ask Your Data
  const [question, setQuestion] = useState("Which agent has the most conversations?");
  const [askResult, setAskResult] = useState<AskDataResult | null>(null);

  // Customer Timeline
  const [contactIdInput, setContactIdInput] = useState("");
  const [timeline, setTimeline] = useState<TimelineResult | null>(null);

  // Autonomous Agents
  const [autoTasks, setAutoTasks] = useState<
    { id: string; name: string; goal_type: string; status: string; budget_usd: number; spent_usd: number; items_processed: number }[]
  >([]);
  const [autoName, setAutoName] = useState("Re-engage cold leads");
  const [autoGoal, setAutoGoal] = useState("reengage_leads");

  // Predictive Insights
  const [predictions, setPredictions] = useState<
    { contact_id: string; name: string; conversion_likelihood: number; churn_risk: string; best_window: string; next_best_action: string; reasons: string[] }[]
  >([]);

  // Widget Customizer
  const [widgetTitle, setWidgetTitle] = useState("Reno Assistant");
  const [widgetGreeting, setWidgetGreeting] = useState("Hi! How can we help you today?");
  const [widgetColor, setWidgetColor] = useState("#8B5CF6");
  const [widgetPosition, setWidgetPosition] = useState<"right" | "left">("right");
  const [widgetQuickReplies, setWidgetQuickReplies] = useState("Book a demo, Check pricing, Talk to support");

  useEffect(() => {
    Promise.all([
      api<Agent[]>("/agents").catch(() => []),
      api<Client[]>("/clients").catch(() => []),
      api<
        { id: string; name: string; goal_type: string; status: string; budget_usd: number; spent_usd: number; items_processed: number }[]
      >("/phase12/autonomous").catch(() => []),
    ]).then(([ag, cl, au]) => {
      setAgents(ag);
      setClients(cl);
      setAutoTasks(au);
      if (ag[0]) setSelectedAgentId(ag[0].id);
      if (cl[0]) setSelectedClientId(cl[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selectedAgentId) return;
    api<{ nodes: FlowNode[]; edges: FlowEdge[]; compiled_prompt: string; warnings: string[] }>(
      `/phase12/studio/${selectedAgentId}`
    )
      .then((res) => {
        setNodes(res.nodes);
        setEdges(res.edges);
        setCompiledPrompt(res.compiled_prompt);
        setFlowWarnings(res.warnings);
      })
      .catch(() => {});
  }, [selectedAgentId]);

  async function handleGenerateCopilot(e: React.FormEvent) {
    e.preventDefault();
    try {
      const res = await api<CopilotDraft>("/phase12/copilot/generate", {
        method: "POST",
        body: JSON.stringify({ brief }),
      });
      setDraft(res);
      toast.success("Agent draft generated");
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleCreateFromDraft() {
    if (!draft || !selectedClientId) return;
    try {
      await api("/agents", {
        method: "POST",
        body: JSON.stringify({
          client_id: selectedClientId,
          name: draft.name,
          greeting: draft.greeting,
          system_prompt: draft.system_prompt,
        }),
      });
      toast.success("Agent created from Copilot draft");
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  function addNode() {
    if (!newNodeLabel.trim()) return;
    const id = `step_${nodes.length + 1}`;
    const lastId = nodes[nodes.length - 1]?.id;
    const nextNodes = [
      ...nodes,
      { id, type: "action", label: newNodeLabel.trim(), instruction: "Execute step and validate output" },
    ];
    const nextEdges = lastId ? [...edges, { source: lastId, target: id }] : edges;
    setNodes(nextNodes);
    setEdges(nextEdges);
    setNewNodeLabel("");
  }

  async function saveFlow() {
    if (!selectedAgentId) return;
    try {
      const res = await api<{ compiled_prompt: string; warnings: string[]; version: number }>(
        `/phase12/studio/${selectedAgentId}`,
        {
          method: "POST",
          body: JSON.stringify({ nodes, edges }),
        }
      );
      setCompiledPrompt(res.compiled_prompt);
      setFlowWarnings(res.warnings);
      toast.success(`Flow saved (v${res.version})`);
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleAskData(e: React.FormEvent) {
    e.preventDefault();
    try {
      const res = await api<AskDataResult>("/phase12/ask-data", {
        method: "POST",
        body: JSON.stringify({ question }),
      });
      setAskResult(res);
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleLoadTimeline(e: React.FormEvent) {
    e.preventDefault();
    if (!contactIdInput.trim()) return;
    try {
      const res = await api<TimelineResult>(`/phase12/timeline/${contactIdInput.trim()}`);
      setTimeline(res);
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleCreateAutonomous(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedClientId) return;
    try {
      await api("/phase12/autonomous", {
        method: "POST",
        body: JSON.stringify({
          client_id: selectedClientId,
          agent_id: selectedAgentId || null,
          name: autoName,
          goal_type: autoGoal,
          budget_usd: 10,
        }),
      });
      toast.success("Autonomous task created");
      const list = await api<typeof autoTasks>("/phase12/autonomous").catch(() => []);
      setAutoTasks(list);
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleStepAutonomous(id: string) {
    try {
      await api(`/phase12/autonomous/${id}/step`, { method: "POST" });
      const list = await api<typeof autoTasks>("/phase12/autonomous").catch(() => []);
      setAutoTasks(list);
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleKillAutonomous(id: string) {
    try {
      await api(`/phase12/autonomous/${id}/kill`, { method: "POST" });
      toast.success("Kill switch activated");
      const list = await api<typeof autoTasks>("/phase12/autonomous").catch(() => []);
      setAutoTasks(list);
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleLoadPredictive() {
    if (!selectedClientId) return;
    try {
      const res = await api<{ predictions: typeof predictions }>(`/phase12/predictive/${selectedClientId}`);
      setPredictions(res.predictions);
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  const tabs: { id: Tab; label: string }[] = [
    { id: "copilot", label: "AI Copilot builder" },
    { id: "flow", label: "Visual flow studio" },
    { id: "ask", label: "Ask your data" },
    { id: "timeline", label: "Customer timeline" },
    { id: "autonomous", label: "Autonomous agents" },
    { id: "predictive", label: "Predictive insights" },
    { id: "widget", label: "Widget customizer" },
  ];

  const maxSeries = Math.max(1, ...(askResult?.series.map((s) => s.value) ?? [1]));

  return (
    <div className="space-y-6">
      <PageHead
        eyebrow="Studio"
        title="Copilot, visual flows & analytics"
        description="Generate agents from a plain-language brief, edit visual conversation flows, query your data, and inspect customer timelines."
      />

      <div className="flex flex-wrap gap-2 border-b pb-3" style={{ borderColor: "var(--line)" }}>
        {tabs.map((tItem) => {
          const active = tab === tItem.id;
          return (
            <button
              key={tItem.id}
              type="button"
              onClick={() => setTab(tItem.id)}
              className="rounded-lg px-3 py-2 text-sm font-medium transition"
              style={
                active
                  ? { background: "var(--accent)", color: "#ffffff" }
                  : { background: "var(--surface)", color: "var(--muted)", border: "1px solid var(--line)" }
              }
            >
              {tItem.label}
            </button>
          );
        })}
      </div>

      {tab === "copilot" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <form onSubmit={handleGenerateCopilot} className="space-y-4 rounded-xl border p-5" style={cardStyle}>
            <h2 className="text-base font-medium" style={{ color: "var(--ink)" }}>
              Describe the business
            </h2>
            <textarea
              rows={4}
              value={brief}
              onChange={(e) => setBrief(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              style={inputStyle}
            />
            <div className="flex flex-wrap items-center gap-3">
              <select
                value={selectedClientId}
                onChange={(e) => setSelectedClientId(e.target.value)}
                className="rounded-lg border px-3 py-2 text-sm"
                style={inputStyle}
              >
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              <button
                type="submit"
                className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white"
                style={{ background: "var(--accent)" }}
              >
                <Sparkles className="h-4 w-4" strokeWidth={1.5} />
                Generate agent
              </button>
            </div>
          </form>

          <div className="rounded-xl border p-5" style={cardStyle}>
            {!draft ? (
              <EmptyState
                icon={<Sparkles size={18} strokeWidth={1.5} />}
                title="No draft generated yet"
                description="Enter a short business description on the left to generate a testable agent configuration."
              />
            ) : (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-medium" style={{ color: "var(--ink)" }}>
                    {draft.name}
                  </h3>
                  <button
                    type="button"
                    onClick={() => void handleCreateFromDraft()}
                    className="rounded-lg px-3 py-1.5 text-sm font-medium text-white"
                    style={{ background: "var(--accent)" }}
                  >
                    Create agent
                  </button>
                </div>
                <p className="text-sm" style={{ color: "var(--muted)" }}>
                  {draft.greeting}
                </p>
                <pre
                  className="whitespace-pre-wrap rounded-lg border p-3 font-mono text-xs"
                  style={{ ...inputStyle }}
                >
                  {draft.system_prompt}
                </pre>
                <div className="flex flex-wrap gap-2">
                  {draft.assumptions.map((a) => (
                    <span key={a} className="rounded px-2 py-0.5 text-xs font-medium" style={{ background: "var(--surface-2)", color: "var(--ink-2)" }}>
                      {a}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "flow" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4" style={cardStyle}>
            <select
              value={selectedAgentId}
              onChange={(e) => setSelectedAgentId(e.target.value)}
              className="rounded-lg border px-3 py-2 text-sm"
              style={inputStyle}
            >
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
            <div className="flex flex-1 gap-2 sm:max-w-md">
              <input
                value={newNodeLabel}
                onChange={(e) => setNewNodeLabel(e.target.value)}
                placeholder="New node label"
                className="flex-1 rounded-lg border px-3 py-2 text-sm"
                style={inputStyle}
              />
              <button
                type="button"
                onClick={addNode}
                className="inline-flex items-center gap-1 rounded-lg border px-3 py-2 text-sm"
                style={{ borderColor: "var(--line)", color: "var(--ink)" }}
              >
                <Plus className="h-4 w-4" strokeWidth={1.5} />
                Add node
              </button>
              <button
                type="button"
                onClick={() => void saveFlow()}
                className="rounded-lg px-4 py-2 text-sm font-medium text-white"
                style={{ background: "var(--accent)" }}
              >
                Save &amp; compile
              </button>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="space-y-3 rounded-xl border p-5" style={cardStyle}>
              <h2 className="text-sm font-medium" style={{ color: "var(--muted)" }}>
                Flow nodes ({nodes.length})
              </h2>
              {nodes.map((node, idx) => (
                <div
                  key={node.id}
                  className="flex items-center justify-between rounded-lg border p-3"
                  style={{ borderColor: "var(--line)", background: "var(--surface-2)" }}
                >
                  <div>
                    <p className="text-sm font-medium" style={{ color: "var(--ink)" }}>
                      {idx + 1}. {node.label}
                    </p>
                    <p className="text-xs" style={{ color: "var(--muted)" }}>
                      {node.instruction}
                    </p>
                  </div>
                  <span className="rounded px-2 py-0.5 text-xs font-medium" style={{ background: "var(--surface)", color: "var(--muted)" }}>{node.type}</span>
                </div>
              ))}
              {flowWarnings.length > 0 && (
                <div className="text-xs" style={{ color: "var(--amber-text)" }}>
                  {flowWarnings.join(" · ")}
                </div>
              )}
            </div>

            <div className="space-y-2 rounded-xl border p-5" style={cardStyle}>
              <h2 className="text-sm font-medium" style={{ color: "var(--muted)" }}>
                Compiled prompt output
              </h2>
              <pre
                className="whitespace-pre-wrap rounded-lg border p-3 font-mono text-xs"
                style={inputStyle}
              >
                {compiledPrompt || "Select an agent to inspect its compiled flow."}
              </pre>
            </div>
          </div>
        </div>
      )}

      {tab === "ask" && (
        <div className="space-y-4">
          <form onSubmit={handleAskData} className="flex flex-col gap-3 rounded-xl border p-4 sm:flex-row" style={cardStyle}>
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about conversations or AI spend"
              className="flex-1 rounded-lg border px-3 py-2 text-sm"
              style={inputStyle}
            />
            <button
              type="submit"
              className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white"
              style={{ background: "var(--accent)" }}
            >
              <BarChart3 className="h-4 w-4" strokeWidth={1.5} />
              Ask data
            </button>
          </form>

          {askResult && (
            <div className="space-y-4 rounded-xl border p-5" style={cardStyle}>
              <p className="text-sm font-medium" style={{ color: "var(--ink)" }}>
                {askResult.answer}
              </p>
              <div className="space-y-3">
                {askResult.series.map((row) => (
                  <div key={row.label} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span style={{ color: "var(--ink-2)" }}>{row.label}</span>
                      <span className="font-mono" style={{ color: "var(--ink)" }}>
                        {row.value} {askResult.metric}
                      </span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full" style={{ background: "var(--surface-2)" }}>
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${Math.max(4, Math.round((row.value / maxSeries) * 100))}%`,
                          background: "var(--accent)",
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "timeline" && (
        <div className="space-y-4">
          <form onSubmit={handleLoadTimeline} className="flex flex-col gap-3 rounded-xl border p-4 sm:flex-row" style={cardStyle}>
            <input
              value={contactIdInput}
              onChange={(e) => setContactIdInput(e.target.value)}
              placeholder="Contact UUID"
              className="flex-1 rounded-lg border px-3 py-2 font-mono text-sm"
              style={inputStyle}
            />
            <button
              type="submit"
              className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white"
              style={{ background: "var(--accent)" }}
            >
              <Clock className="h-4 w-4" strokeWidth={1.5} />
              Load timeline
            </button>
          </form>

          {!timeline ? (
            <div className="rounded-xl border" style={cardStyle}>
              <EmptyState
                icon={<GitBranch size={18} strokeWidth={1.5} />}
                title="Enter a contact ID"
                description="Inspect all conversations, bookings, orders, and consent events for a customer in one timeline."
              />
            </div>
          ) : (
            <div className="space-y-4 rounded-xl border p-5" style={cardStyle}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-medium" style={{ color: "var(--ink)" }}>
                    {timeline.contact.name || "Contact"}
                  </h2>
                  <p className="font-mono text-xs" style={{ color: "var(--muted)" }}>
                    {timeline.contact.phone || timeline.contact.email || timeline.contact.id}
                  </p>
                </div>
                <span className="rounded px-2 py-0.5 text-xs font-medium" style={{ background: "var(--surface-2)", color: "var(--ink-2)" }}>{timeline.contact.pipeline_stage}</span>
              </div>
              <div className="divide-y" style={{ borderColor: "var(--line)" }}>
                {timeline.events.map((ev, i) => (
                  <div key={`${ev.timestamp}-${i}`} className="flex items-center justify-between py-2.5 text-sm">
                    <span style={{ color: "var(--ink)" }}>{ev.title}</span>
                    <span className="font-mono text-xs" style={{ color: "var(--muted)" }}>
                      {ev.kind}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "autonomous" && (
        <div className="space-y-4">
          <form onSubmit={handleCreateAutonomous} className="grid gap-3 rounded-xl border p-4 sm:grid-cols-4" style={cardStyle}>
            <select
              value={selectedClientId}
              onChange={(e) => setSelectedClientId(e.target.value)}
              className="rounded-lg border px-3 py-2 text-sm"
              style={inputStyle}
            >
              {clients.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <input
              value={autoName}
              onChange={(e) => setAutoName(e.target.value)}
              placeholder="Task name"
              className="rounded-lg border px-3 py-2 text-sm"
              style={inputStyle}
            />
            <select
              value={autoGoal}
              onChange={(e) => setAutoGoal(e.target.value)}
              className="rounded-lg border px-3 py-2 text-sm"
              style={inputStyle}
            >
              <option value="reengage_leads">Re-engage cold leads</option>
              <option value="chase_unpaid">Chase unpaid invoices</option>
              <option value="reconcile_orders">Reconcile orders</option>
            </select>
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white"
              style={{ background: "var(--accent)" }}
            >
              <Bot size={16} strokeWidth={1.5} />
              Launch task
            </button>
          </form>

          <div className="divide-y rounded-xl border" style={cardStyle}>
            {autoTasks.length === 0 ? (
              <EmptyState icon={<Bot size={18} strokeWidth={1.5} />} title="No autonomous tasks" description="Create a budgeted background task with a kill switch." />
            ) : (
              autoTasks.map((tItem) => (
                <div key={tItem.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="text-sm font-medium" style={{ color: "var(--ink)" }}>
                      {tItem.name}
                    </p>
                    <p className="font-mono text-xs" style={{ color: "var(--muted)" }}>
                      {tItem.goal_type} · {tItem.items_processed} processed · ${tItem.spent_usd} / ${tItem.budget_usd} · {tItem.status}
                    </p>
                  </div>
                  {tItem.status !== "killed" && (
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => void handleStepAutonomous(tItem.id)}
                        className="rounded-lg border px-3 py-1.5 text-xs font-medium"
                        style={{ borderColor: "var(--line)", color: "var(--ink)" }}
                      >
                        Run step
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleKillAutonomous(tItem.id)}
                        className="rounded-lg px-3 py-1.5 text-xs font-medium"
                        style={{ background: "var(--red-soft)", color: "var(--red-text)" }}
                      >
                        Kill switch
                      </button>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === "predictive" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 rounded-xl border p-4" style={cardStyle}>
            <select
              value={selectedClientId}
              onChange={(e) => setSelectedClientId(e.target.value)}
              className="rounded-lg border px-3 py-2 text-sm"
              style={inputStyle}
            >
              {clients.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void handleLoadPredictive()}
              className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white"
              style={{ background: "var(--accent)" }}
            >
              <TrendingUp size={16} strokeWidth={1.5} />
              Compute predictions
            </button>
          </div>

          <div className="divide-y rounded-xl border" style={cardStyle}>
            {predictions.length === 0 ? (
              <EmptyState icon={<TrendingUp size={18} strokeWidth={1.5} />} title="No predictions loaded" description="Select a client and compute explainable conversion & churn predictions." />
            ) : (
              predictions.map((p) => (
                <div key={p.contact_id} className="space-y-1 p-4">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-medium" style={{ color: "var(--ink)" }}>
                      {p.name}
                    </p>
                    <span className="font-mono text-xs font-medium" style={{ color: "var(--accent-text)" }}>
                      {p.conversion_likelihood}% convert · risk: {p.churn_risk}
                    </span>
                  </div>
                  <p className="text-xs" style={{ color: "var(--muted)" }}>
                    Next best action: {p.next_best_action} · Best window: {p.best_window}
                  </p>
                  <p className="text-xs" style={{ color: "var(--ink-2)" }}>
                    Reasons: {p.reasons.join("; ")}
                  </p>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === "widget" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-4 rounded-xl border p-5" style={cardStyle}>
            <h2 className="text-base font-medium" style={{ color: "var(--ink)" }}>
              Widget appearance
            </h2>
            <div>
              <label className="text-xs" style={{ color: "var(--muted)" }}>
                Launcher title
              </label>
              <input
                value={widgetTitle}
                onChange={(e) => setWidgetTitle(e.target.value)}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="text-xs" style={{ color: "var(--muted)" }}>
                Greeting message
              </label>
              <input
                value={widgetGreeting}
                onChange={(e) => setWidgetGreeting(e.target.value)}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                style={inputStyle}
              />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="text-xs" style={{ color: "var(--muted)" }}>
                  Brand color
                </label>
                <input
                  type="color"
                  value={widgetColor}
                  onChange={(e) => setWidgetColor(e.target.value)}
                  className="mt-1 h-10 w-full rounded-lg border p-1"
                  style={inputStyle}
                />
              </div>
              <div>
                <label className="text-xs" style={{ color: "var(--muted)" }}>
                  Position
                </label>
                <select
                  value={widgetPosition}
                  onChange={(e) => setWidgetPosition(e.target.value as "right" | "left")}
                  className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                  style={inputStyle}
                >
                  <option value="right">Bottom right</option>
                  <option value="left">Bottom left</option>
                </select>
              </div>
            </div>
            <div>
              <label className="text-xs" style={{ color: "var(--muted)" }}>
                Quick replies (comma-separated)
              </label>
              <input
                value={widgetQuickReplies}
                onChange={(e) => setWidgetQuickReplies(e.target.value)}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="text-xs" style={{ color: "var(--muted)" }}>
                Embed snippet
              </label>
              <pre className="mt-1 overflow-x-auto rounded-lg border p-3 font-mono text-xs" style={inputStyle}>
                {`<script src="${typeof window !== "undefined" ? window.location.origin : "https://your-domain"}/widget.js" data-color="${widgetColor}" data-position="${widgetPosition}"></script>`}
              </pre>
            </div>
          </div>

          <div className="flex flex-col justify-between rounded-xl border p-5" style={cardStyle}>
            <h2 className="text-sm font-medium" style={{ color: "var(--muted)" }}>
              Live preview ({widgetPosition})
            </h2>
            <div className={`mt-4 flex ${widgetPosition === "right" ? "justify-end" : "justify-start"}`}>
              <div className="w-full max-w-xs overflow-hidden rounded-xl border" style={{ borderColor: "var(--line)", background: "var(--surface-2)" }}>
                <div className="flex items-center gap-2 px-4 py-3 text-sm font-medium text-white" style={{ background: widgetColor }}>
                  <MessageSquare size={16} strokeWidth={1.5} />
                  {widgetTitle}
                </div>
                <div className="space-y-3 p-4">
                  <div className="rounded-lg border p-2.5 text-xs" style={{ background: "var(--surface)", borderColor: "var(--line)", color: "var(--ink)" }}>
                    {widgetGreeting}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {widgetQuickReplies
                      .split(",")
                      .map((q) => q.trim())
                      .filter(Boolean)
                      .slice(0, 4)
                      .map((chip) => (
                        <span
                          key={chip}
                          className="rounded-full border px-2.5 py-1 text-xs"
                          style={{ borderColor: widgetColor, color: widgetColor }}
                        >
                          {chip}
                        </span>
                      ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
