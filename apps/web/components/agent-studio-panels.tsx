"use client";

import { FormEvent, useEffect, useState } from "react";
import { CheckCircle2, Clock, History, Play, Plus, RotateCcw, Save, ShieldCheck, Sparkles, Trash2, Webhook, XCircle } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { PROVIDERS } from "@/lib/providers";
import { useToast } from "@/components/toast";
import type { Agent, AgentApproval, AgentMemory, AgentTask, AgentTool, AgentVersion, AgentWebhook, TestSession } from "@/types";

export function MemoryPanel({
  agent,
  onUpdated,
}: {
  agent: Agent;
  onUpdated: () => Promise<void>;
}) {
  const toast = useToast();
  const [memories, setMemories] = useState<AgentMemory[]>([]);
  const [enabled, setEnabled] = useState(Boolean(agent.memory_enabled));
  const [retention, setRetention] = useState(agent.memory_retention_days ?? 90);
  const [content, setContent] = useState("");
  const [kind, setKind] = useState<"fact" | "summary" | "preference">("fact");
  const [contactId, setContactId] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const rows = await api<AgentMemory[]>(`/agents/${agent.id}/memories`);
    setMemories(rows);
  };

  useEffect(() => {
    load().catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agent.id]);

  const saveSettings = async () => {
    setBusy(true);
    try {
      await api(`/agents/${agent.id}`, {
        method: "PATCH",
        body: JSON.stringify({ memory_enabled: enabled, memory_retention_days: retention }),
      });
      await onUpdated();
      toast.success("Memory settings saved");
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const addMemory = async (e: FormEvent) => {
    e.preventDefault();
    if (!content.trim()) return;
    setBusy(true);
    try {
      await api(`/agents/${agent.id}/memories`, {
        method: "POST",
        body: JSON.stringify({ content: content.trim(), kind, contact_identifier: contactId.trim() }),
      });
      setContent("");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const removeMemory = async (id: string) => {
    await api(`/agents/${agent.id}/memories/${id}`, { method: "DELETE" });
    await load();
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <section className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Long-Term Memory Configuration</h3>
        <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
            <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
            <span>Enable persistent long-term memory across conversations</span>
          </label>
          <label className="field" style={{ width: 180 }}>
            <span>Retention (days, 0 = forever)</span>
            <input type="number" min={0} max={3650} className="input" value={retention} onChange={(e) => setRetention(Number(e.target.value))} />
          </label>
          <button type="button" className="button primary" onClick={saveSettings} disabled={busy}>
            <Save size={14} /> Save
          </button>
        </div>
      </section>

      <section className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Stored Memories ({memories.length})</h3>
        <form onSubmit={addMemory} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <select className="input" style={{ width: 130 }} value={kind} onChange={(e) => setKind(e.target.value as "fact" | "summary" | "preference")}>
            <option value="fact">Fact</option>
            <option value="preference">Preference</option>
            <option value="summary">Summary</option>
          </select>
          <input className="input" style={{ width: 180 }} value={contactId} onChange={(e) => setContactId(e.target.value)} placeholder="Contact ID (optional)" />
          <input className="input" style={{ flex: "1 1 240px" }} value={content} onChange={(e) => setContent(e.target.value)} placeholder="Memory fact or preference…" required />
          <button type="submit" className="button primary" disabled={busy}><Plus size={14} /> Add</button>
        </form>
        {memories.length ? (
          <div className="table-shell">
            <table className="data-table">
              <thead><tr><th>Kind</th><th>Contact</th><th>Content</th><th /></tr></thead>
              <tbody>
                {memories.map((m) => (
                  <tr key={m.id}>
                    <td><span className="pill">{m.kind}</span></td>
                    <td>{m.contact_identifier || "Global"}</td>
                    <td>{m.content}</td>
                    <td style={{ textAlign: "right" }}>
                      <button type="button" className="button secondary" onClick={() => removeMemory(m.id)}><Trash2 size={13} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>No long-term memories stored yet.</p>
        )}
      </section>
    </div>
  );
}

export function VersionsPanel({ agentId, onRolledBack }: { agentId: string; onRolledBack: () => Promise<void> }) {
  const { t } = useLanguage();
  const toast = useToast();
  const [versions, setVersions] = useState<AgentVersion[]>([]);

  const load = async () => {
    const rows = await api<AgentVersion[]>(`/agents/${agentId}/versions`);
    setVersions(rows);
  };

  useEffect(() => {
    load().catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agentId]);

  const rollback = async (v: AgentVersion) => {
    try {
      await api(`/agents/${agentId}/versions/${v.id}/rollback`, { method: "POST" });
      toast.success(t("platform.builder.rollbackDone", { version: v.version_number }));
      await onRolledBack();
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  return (
    <section className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <History size={16} />
        <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Version History ({versions.length})</h3>
      </div>
      {!versions.length ? (
        <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>Versions are automatically snapshotted every time you save changes to this agent.</p>
      ) : (
        <div className="table-shell">
          <table className="data-table">
            <thead><tr><th>Version</th><th>Note</th><th>Model</th><th>Saved</th><th /></tr></thead>
            <tbody>
              {versions.map((v) => (
                <tr key={v.id}>
                  <td><strong>v{v.version_number}</strong></td>
                  <td>{v.change_note || "Configuration update"}</td>
                  <td><code>{String(v.snapshot?.model || "—")}</code></td>
                  <td>{new Date(v.created_at).toLocaleString()}</td>
                  <td style={{ textAlign: "right" }}>
                    <button type="button" className="button secondary" onClick={() => rollback(v)}>
                      <RotateCcw size={13} /> {t("platform.builder.rollback")}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function AutonomousPanel({
  agent,
  tools,
  onUpdated,
}: {
  agent: Agent;
  tools: AgentTool[];
  onUpdated: () => Promise<void>;
}) {
  const toast = useToast();
  const [approvals, setApprovals] = useState<AgentApproval[]>([]);
  const [tasks, setTasks] = useState<AgentTask[]>([]);
  const [allAgents, setAllAgents] = useState<Agent[]>([]);
  const [approvalTools, setApprovalTools] = useState<string[]>(agent.approval_required_tools || []);
  const [handoffIds, setHandoffIds] = useState<string[]>(agent.handoff_agent_ids || []);
  const [taskTitle, setTaskTitle] = useState("");
  const [taskInput, setTaskInput] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const [ap, tk, ag] = await Promise.all([
      api<AgentApproval[]>(`/agents/${agent.id}/approvals`),
      api<AgentTask[]>(`/agents/${agent.id}/tasks`),
      api<Agent[]>("/agents"),
    ]);
    setApprovals(ap);
    setTasks(tk);
    setAllAgents(ag.filter((a) => a.id !== agent.id));
  };

  useEffect(() => {
    load().catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agent.id]);

  const saveControls = async () => {
    setBusy(true);
    try {
      await api(`/agents/${agent.id}`, {
        method: "PATCH",
        body: JSON.stringify({ approval_required_tools: approvalTools, handoff_agent_ids: handoffIds }),
      });
      await onUpdated();
      toast.success("Autonomous policies saved");
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const decide = async (id: string, decision: "approved" | "rejected") => {
    try {
      await api(`/agents/${agent.id}/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, note: "" }),
      });
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  const runTask = async (e: FormEvent) => {
    e.preventDefault();
    if (!taskInput.trim()) return;
    setBusy(true);
    try {
      await api(`/agents/${agent.id}/tasks`, {
        method: "POST",
        body: JSON.stringify({ title: taskTitle.trim() || "Autonomous Task", input_text: taskInput.trim() }),
      });
      setTaskTitle("");
      setTaskInput("");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <section className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Human Approval & Multi-Agent Collaboration</h3>
          <button type="button" className="button primary" onClick={saveControls} disabled={busy}><Save size={14} /> Save Policies</button>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16 }}>
          <div>
            <strong style={{ fontSize: 13 }}>Require approval before running tools:</strong>
            <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8 }}>
              {tools.length ? tools.map((tl) => (
                <label key={tl.id} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                  <input
                    type="checkbox"
                    checked={approvalTools.includes(tl.name)}
                    onChange={(e) =>
                      setApprovalTools((prev) => e.target.checked ? [...prev, tl.name] : prev.filter((x) => x !== tl.name))
                    }
                  />
                  <span>{tl.name}</span>
                </label>
              )) : <span style={{ fontSize: 12, color: "var(--muted)" }}>No custom tools configured yet.</span>}
            </div>
          </div>
          <div>
            <strong style={{ fontSize: 13 }}>Allow delegation (agent-to-agent handoff) to:</strong>
            <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8 }}>
              {allAgents.length ? allAgents.map((peer) => (
                <label key={peer.id} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                  <input
                    type="checkbox"
                    checked={handoffIds.includes(peer.id)}
                    onChange={(e) =>
                      setHandoffIds((prev) => e.target.checked ? [...prev, peer.id] : prev.filter((x) => x !== peer.id))
                    }
                  />
                  <span>{peer.name} {peer.role ? `(${peer.role})` : ""}</span>
                </label>
              )) : <span style={{ fontSize: 12, color: "var(--muted)" }}>No other agents in workspace.</span>}
            </div>
          </div>
        </div>
      </section>

      <section className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}><ShieldCheck size={15} style={{ marginRight: 6 }} /> Approval Queue ({approvals.filter((a) => a.status === "pending").length} pending)</h3>
        {approvals.length ? (
          <div className="table-shell">
            <table className="data-table">
              <thead><tr><th>Tool</th><th>Arguments</th><th>Status</th><th /></tr></thead>
              <tbody>
                {approvals.map((a) => (
                  <tr key={a.id}>
                    <td><strong>{a.tool_name}</strong></td>
                    <td><code>{JSON.stringify(a.arguments)}</code></td>
                    <td><span className="pill">{a.status}</span></td>
                    <td style={{ textAlign: "right", display: "flex", gap: 6, justifyContent: "flex-end" }}>
                      {a.status === "pending" && (
                        <>
                          <button type="button" className="button primary" onClick={() => decide(a.id, "approved")}><CheckCircle2 size={13} /> Approve</button>
                          <button type="button" className="button secondary" onClick={() => decide(a.id, "rejected")}><XCircle size={13} /> Reject</button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>No approval requests queued.</p>}
      </section>

      <section className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}><Clock size={15} style={{ marginRight: 6 }} /> Autonomous Task Execution</h3>
        <form onSubmit={runTask} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input className="input" style={{ width: 200 }} value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} placeholder="Task title" />
          <input className="input" style={{ flex: "1 1 260px" }} value={taskInput} onChange={(e) => setTaskInput(e.target.value)} placeholder="Describe multi-step goal for this agent…" required />
          <button type="submit" className="button primary" disabled={busy}><Play size={14} /> Run Task</button>
        </form>
        {tasks.map((tk) => (
          <div key={tk.id} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
              <strong>{tk.title}</strong>
              <span className="pill">{tk.status} · {tk.tokens_used} tokens</span>
            </div>
            <p style={{ margin: "0 0 6px", fontSize: 12, color: "var(--muted)" }}>{tk.input_text}</p>
            {tk.output_text && <div style={{ fontSize: 13, whiteSpace: "pre-wrap" }}>{tk.output_text}</div>}
            {tk.error && <div style={{ fontSize: 12, color: "#dc2626" }}>{tk.error}</div>}
          </div>
        ))}
      </section>
    </div>
  );
}

export function WebhooksPanel({ agentId }: { agentId: string }) {
  const toast = useToast();
  const [hooks, setHooks] = useState<AgentWebhook[]>([]);
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [secret, setSecret] = useState("");

  const load = async () => {
    const rows = await api<AgentWebhook[]>(`/developer/agents/${agentId}/webhooks`);
    setHooks(rows);
  };

  useEffect(() => {
    load().catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agentId]);

  const addHook = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api(`/developer/agents/${agentId}/webhooks`, {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), url: url.trim(), secret: secret.trim() || null }),
      });
      setName(""); setUrl(""); setSecret("");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  const testHook = async (id: string) => {
    try {
      const res = await api<{ ok: boolean }>(`/developer/agents/${agentId}/webhooks/${id}/test`, { method: "POST" });
      toast.success(res.ok ? "Test webhook delivered" : "Delivery failed");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  const removeHook = async (id: string) => {
    await api(`/developer/agents/${agentId}/webhooks/${id}`, { method: "DELETE" });
    await load();
  };

  return (
    <section className="panel" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}><Webhook size={15} style={{ marginRight: 6 }} /> Outbound Agent Webhooks</h3>
      <form onSubmit={addHook} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <input className="input" style={{ width: 170 }} value={name} onChange={(e) => setName(e.target.value)} placeholder="Webhook name" required />
        <input className="input" style={{ flex: "1 1 240px" }} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://api.example.com/webhook" required />
        <input className="input" style={{ width: 160 }} value={secret} onChange={(e) => setSecret(e.target.value)} placeholder="HMAC secret (optional)" />
        <button type="submit" className="button primary"><Plus size={14} /> Add</button>
      </form>
      {hooks.length ? (
        <div className="table-shell">
          <table className="data-table">
            <thead><tr><th>Name</th><th>URL</th><th>Events</th><th /></tr></thead>
            <tbody>
              {hooks.map((h) => (
                <tr key={h.id}>
                  <td><strong>{h.name}</strong></td>
                  <td><code>{h.url}</code></td>
                  <td>{h.events.join(", ")}</td>
                  <td style={{ textAlign: "right", display: "flex", gap: 6, justifyContent: "flex-end" }}>
                    <button type="button" className="button secondary" onClick={() => testHook(h.id)}>Test</button>
                    <button type="button" className="button secondary" onClick={() => removeHook(h.id)}><Trash2 size={13} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>No webhooks configured for this agent.</p>}
    </section>
  );
}

export function ModelComparePanel({ agent }: { agent: Agent }) {
  const toast = useToast();
  const [prompt, setPrompt] = useState("Summarize your role and how you can help me.");
  const [modelA, setModelA] = useState(`${agent.provider}:${agent.model}`);
  const [modelB, setModelB] = useState("openai:gpt-4.1-mini");
  const [results, setResults] = useState<{ provider: string; model: string; text?: string; error?: string; input_tokens?: number; output_tokens?: number; duration_ms?: number }[]>([]);
  const [sessions, setSessions] = useState<TestSession[]>([]);
  const [busy, setBusy] = useState(false);

  const allChoices = PROVIDERS.flatMap((p) => p.models.map((m) => ({ key: `${p.id}:${m.id}`, label: `${p.label} — ${m.label}` })));

  const loadSessions = async () => {
    const rows = await api<TestSession[]>(`/agents/${agent.id}/test-sessions`);
    setSessions(rows);
  };

  useEffect(() => {
    loadSessions().catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agent.id]);

  const runCompare = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const parse = (val: string) => {
        const idx = val.indexOf(":");
        return { provider: val.slice(0, idx), model: val.slice(idx + 1) };
      };
      const res = await api<{ results: typeof results }>(`/agents/${agent.id}/compare`, {
        method: "POST",
        body: JSON.stringify({ prompt, targets: [parse(modelA), parse(modelB)] }),
      });
      setResults(res.results);
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const saveCurrentSession = async () => {
    if (!results.length) return;
    await api(`/agents/${agent.id}/test-sessions`, {
      method: "POST",
      body: JSON.stringify({
        name: `Comparison: ${prompt.slice(0, 40)}`,
        model_used: results.map((r) => r.model).join(" vs "),
        messages: results.map((r) => ({ role: "assistant", content: `[${r.provider}/${r.model}] ${r.text || r.error}` })),
        total_input_tokens: results.reduce((s, r) => s + (r.input_tokens || 0), 0),
        total_output_tokens: results.reduce((s, r) => s + (r.output_tokens || 0), 0),
      }),
    });
    toast.success("Test session saved");
    await loadSessions();
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16, marginTop: 16 }}>
      <section className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}><Sparkles size={15} style={{ marginRight: 6 }} /> Side-by-Side Model Comparison</h3>
          {results.length > 0 && (
            <button type="button" className="button secondary" onClick={saveCurrentSession}><Save size={13} /> Save Session</button>
          )}
        </div>
        <form onSubmit={runCompare} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <select className="input" value={modelA} onChange={(e) => setModelA(e.target.value)}>
              {allChoices.map((c) => <option key={`a_${c.key}`} value={c.key}>{c.label}</option>)}
            </select>
            <select className="input" value={modelB} onChange={(e) => setModelB(e.target.value)}>
              {allChoices.map((c) => <option key={`b_${c.key}`} value={c.key}>{c.label}</option>)}
            </select>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <input className="input" style={{ flex: 1 }} value={prompt} onChange={(e) => setPrompt(e.target.value)} required />
            <button type="submit" className="button primary" disabled={busy}>{busy ? "Running…" : "Compare"}</button>
          </div>
        </form>
        {results.length > 0 && (
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            {results.map((r, i) => (
              <div key={i} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8, fontSize: 12 }}>
                  <strong>{r.provider}/{r.model}</strong>
                  <span style={{ color: "var(--muted)" }}>{r.duration_ms ?? 0}ms · {(r.input_tokens ?? 0) + (r.output_tokens ?? 0)} tok</span>
                </div>
                {r.error ? <div style={{ color: "#dc2626", fontSize: 13 }}>{r.error}</div> : <div style={{ fontSize: 13, whiteSpace: "pre-wrap" }}>{r.text}</div>}
              </div>
            ))}
          </div>
        )}
      </section>

      {sessions.length > 0 && (
        <section className="panel">
          <h3 style={{ margin: "0 0 10px", fontSize: 14, fontWeight: 600 }}>Saved Test Sessions ({sessions.length})</h3>
          <div className="table-shell">
            <table className="data-table">
              <thead><tr><th>Session</th><th>Model</th><th>Tokens</th><th>Created</th></tr></thead>
              <tbody>
                {sessions.map((s) => (
                  <tr key={s.id}>
                    <td><strong>{s.name}</strong></td>
                    <td><code>{s.model_used}</code></td>
                    <td>{s.total_input_tokens + s.total_output_tokens}</td>
                    <td>{new Date(s.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
