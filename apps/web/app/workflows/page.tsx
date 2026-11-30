"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { Copy, Pause, Play, Plus, RefreshCw, Trash2, Workflow } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { EmptyState, Modal, PageHead } from "@/components/ui";
import { WorkflowEditor } from "@/components/workflow-editor";
import { useToast } from "@/components/toast";
import type { Agent, AutomationWorkflow, WorkflowGraph, WorkflowRun } from "@/types";

export default function WorkflowsPage() {
  const { t } = useLanguage();
  const toast = useToast();
  const [workflows, setWorkflows] = useState<AutomationWorkflow[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [selected, setSelected] = useState<AutomationWorkflow | null>(null);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState("");
  const [triggerType, setTriggerType] = useState<"manual" | "schedule" | "webhook" | "event">("manual");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const [wfs, ags] = await Promise.all([
      api<AutomationWorkflow[]>("/workflows"),
      api<Agent[]>("/agents"),
    ]);
    setWorkflows(wfs);
    setAgents(ags);
    if (selected) {
      const updated = wfs.find((w) => w.id === selected.id) || null;
      setSelected(updated);
      if (updated) {
        api<WorkflowRun[]>(`/workflows/${updated.id}/runs`).then(setRuns).catch(() => {});
      }
    }
  };

  useEffect(() => {
    load().catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selectWorkflow = async (wf: AutomationWorkflow) => {
    setSelected(wf);
    const r = await api<WorkflowRun[]>(`/workflows/${wf.id}/runs`).catch(() => []);
    setRuns(r);
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      const created = await api<AutomationWorkflow>("/workflows", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), trigger_type: triggerType }),
      });
      setCreateOpen(false);
      setName("");
      await load();
      await selectWorkflow(created);
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const saveGraph = async (graph: WorkflowGraph) => {
    if (!selected) return;
    setBusy(true);
    try {
      await api(`/workflows/${selected.id}`, { method: "PATCH", body: JSON.stringify({ graph }) });
      toast.success("Workflow saved");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const toggleStatus = async (wf: AutomationWorkflow) => {
    const next = wf.status === "published" ? "paused" : "published";
    await api(`/workflows/${wf.id}`, { method: "PATCH", body: JSON.stringify({ status: next }) });
    await load();
  };

  const runNow = async (wf: AutomationWorkflow) => {
    setBusy(true);
    try {
      const res = await api<WorkflowRun>(`/workflows/${wf.id}/run`, { method: "POST", body: JSON.stringify({}) });
      toast.success(`Run ${res.status}`);
      await selectWorkflow(wf);
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const retryRun = async (runId: string) => {
    if (!selected) return;
    await api(`/workflows/${selected.id}/runs/${runId}/retry`, { method: "POST" });
    await selectWorkflow(selected);
  };

  const cloneWf = async (wf: AutomationWorkflow) => {
    await api(`/workflows/${wf.id}/clone`, { method: "POST" });
    await load();
  };

  const removeWf = async (wf: AutomationWorkflow) => {
    await api(`/workflows/${wf.id}`, { method: "DELETE" });
    if (selected?.id === wf.id) setSelected(null);
    await load();
  };

  return (
    <div className="page">
      <PageHead
        eyebrow={t("workflows.eyebrow")}
        title={t("workflows.title")}
        description={t("workflows.description")}
        action={
          <button type="button" className="button primary" onClick={() => setCreateOpen(true)}>
            <Plus size={16} /> New Workflow
          </button>
        }
      />

      <section className="metrics-grid" style={{ marginBottom: 20 }}>
        <article className="metric-card">
          <div className="metric-card-head"><small>Automation Workflows</small><span className="live-dot" /></div>
          <strong>{workflows.length}</strong>
          <p>{workflows.filter((w) => w.status === "published").length} published</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head"><small>{t("workflows.metricActive")}</small></div>
          <strong>{agents.filter((a) => a.is_active).length}</strong>
          <p>{agents.length} total agents</p>
        </article>
      </section>

      <div className="panel" style={{ marginBottom: 20 }}>
        {!workflows.length ? (
          <EmptyState icon={<Workflow size={20} />} title="No automation workflows yet" body="Create a visual workflow to connect triggers, AI agents, APIs, approvals, and notifications." />
        ) : (
          <div className="table-shell">
            <table className="data-table">
              <thead><tr><th>Workflow</th><th>Trigger</th><th>Version</th><th>Status</th><th /></tr></thead>
              <tbody>
                {workflows.map((wf) => (
                  <tr key={wf.id} onClick={() => selectWorkflow(wf)} style={{ cursor: "pointer", background: selected?.id === wf.id ? "var(--bg-subtle, rgba(7,89,133,0.06))" : undefined }}>
                    <td><strong>{wf.name}</strong></td>
                    <td><span className="pill">{wf.trigger_type}</span></td>
                    <td>v{wf.version}</td>
                    <td><span className="pill">{wf.status}</span></td>
                    <td style={{ textAlign: "right", display: "flex", gap: 6, justifyContent: "flex-end" }} onClick={(e) => e.stopPropagation()}>
                      <button type="button" className="button secondary" onClick={() => runNow(wf)} disabled={busy} title="Run"><Play size={13} /></button>
                      <button type="button" className="button secondary" onClick={() => toggleStatus(wf)} title="Pause/Resume"><Pause size={13} /></button>
                      <button type="button" className="button secondary" onClick={() => cloneWf(wf)} title="Clone"><Copy size={13} /></button>
                      <button type="button" className="button secondary" onClick={() => removeWf(wf)} title="Delete"><Trash2 size={13} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selected && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <WorkflowEditor key={selected.id} initialGraph={selected.graph} onSave={saveGraph} saving={busy} />
          <section className="panel">
            <h3 style={{ margin: "0 0 10px", fontSize: 15, fontWeight: 600 }}>Execution History ({runs.length})</h3>
            {runs.length ? (
              <div className="table-shell">
                <table className="data-table">
                  <thead><tr><th>Run ID</th><th>Status</th><th>Steps</th><th>Started</th><th /></tr></thead>
                  <tbody>
                    {runs.map((r) => (
                      <tr key={r.id}>
                        <td><code>{r.id.slice(0, 8)}</code></td>
                        <td><span className="pill">{r.status}</span></td>
                        <td>{r.logs.length} steps {r.error ? `· ${r.error}` : ""}</td>
                        <td>{new Date(r.started_at).toLocaleString()}</td>
                        <td style={{ textAlign: "right" }}>
                          {r.status === "failed" && (
                            <button type="button" className="button secondary" onClick={() => retryRun(r.id)}>
                              <RefreshCw size={13} /> Retry
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>No runs recorded yet. Click Play above to test this workflow.</p>}
          </section>
        </div>
      )}

      {createOpen && (
        <Modal open title="Create Automation Workflow" onClose={() => setCreateOpen(false)}>
          <form onSubmit={handleCreate} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <label className="field"><span>Workflow Name</span><input className="input" value={name} onChange={(e) => setName(e.target.value)} required /></label>
            <label className="field">
              <span>Trigger Type</span>
              <select className="input" value={triggerType} onChange={(e) => setTriggerType(e.target.value as typeof triggerType)}>
                <option value="manual">Manual</option>
                <option value="webhook">Webhook</option>
                <option value="schedule">Schedule</option>
                <option value="event">Event</option>
              </select>
            </label>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" className="button secondary" onClick={() => setCreateOpen(false)}>{t("common.cancel")}</button>
              <button type="submit" className="button primary" disabled={busy}>{t("common.create")}</button>
            </div>
          </form>
        </Modal>
      )}
      <div style={{ marginTop: 20, fontSize: 12, color: "var(--muted)" }}>
        Need per-agent channel schedules? Configure them in <Link href="/agents" className="table-link">AI Agents</Link>.
      </div>
    </div>
  );
}
