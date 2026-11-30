"use client";

import { FormEvent, useEffect, useState } from "react";
import { Briefcase, CheckSquare, Plus } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { PageHead } from "@/components/ui";
import { useToast } from "@/components/toast";
import type { CrmContact, CrmDeal } from "@/types";

const STAGES = ["lead", "qualified", "proposal", "negotiation", "won", "lost"] as const;

export default function CrmPage() {
  const toast = useToast();
  const [contacts, setContacts] = useState<CrmContact[]>([]);
  const [deals, setDeals] = useState<CrmDeal[]>([]);
  const [tasks, setTasks] = useState<{ id: string; title: string; status: string }[]>([]);
  const [dealTitle, setDealTitle] = useState("");
  const [dealValue, setDealValue] = useState("1000");
  const [taskTitle, setTaskTitle] = useState("");

  const load = async () => {
    const [c, d, t] = await Promise.all([
      api<CrmContact[]>("/crm/contacts").catch(() => []),
      api<CrmDeal[]>("/crm/deals").catch(() => []),
      api<{ id: string; title: string; status: string }[]>("/crm/tasks").catch(() => []),
    ]);
    setContacts(c);
    setDeals(d);
    setTasks(t);
  };

  useEffect(() => {
    load();
  }, []);

  const addDeal = async (e: FormEvent) => {
    e.preventDefault();
    if (!dealTitle.trim()) return;
    try {
      await api("/crm/deals", { method: "POST", body: JSON.stringify({ title: dealTitle.trim(), value_usd: Number(dealValue) || 0, stage: "qualified" }) });
      setDealTitle("");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  const moveDeal = async (id: string, stage: string) => {
    await api(`/crm/deals/${id}`, { method: "PATCH", body: JSON.stringify({ stage }) });
    await load();
  };

  const addTask = async (e: FormEvent) => {
    e.preventDefault();
    if (!taskTitle.trim()) return;
    await api("/crm/tasks", { method: "POST", body: JSON.stringify({ title: taskTitle.trim() }) });
    setTaskTitle("");
    await load();
  };

  return (
    <div className="page">
      <PageHead eyebrow="CRM" title="Business CRM & Pipeline" description="Manage contacts, lead scores, lifecycle stages, sales deals, and follow-up tasks." />

      <section className="metrics-grid" style={{ marginBottom: 20 }}>
        <article className="metric-card"><div className="metric-card-head"><small>Contacts</small></div><strong>{contacts.length}</strong><p>Unified across channels</p></article>
        <article className="metric-card"><div className="metric-card-head"><small>Active Deals</small></div><strong>{deals.length}</strong><p>${deals.reduce((s, d) => s + d.value_usd, 0).toLocaleString()} pipeline</p></article>
        <article className="metric-card"><div className="metric-card-head"><small>Open Tasks</small></div><strong>{tasks.filter((t) => t.status === "open").length}</strong><p>{tasks.length} total tasks</p></article>
      </section>

      <section className="panel" style={{ marginBottom: 20 }}>
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}><Briefcase size={15} style={{ marginRight: 6 }} /> Sales Pipeline</h2>
        <form onSubmit={addDeal} style={{ display: "flex", gap: 8, marginBottom: 14, flexWrap: "wrap" }}>
          <input className="input" style={{ flex: "1 1 220px" }} value={dealTitle} onChange={(e) => setDealTitle(e.target.value)} placeholder="Deal title (e.g. Acme Annual Plan)" required />
          <input className="input" style={{ width: 140 }} type="number" min={0} value={dealValue} onChange={(e) => setDealValue(e.target.value)} placeholder="Value USD" />
          <button type="submit" className="button primary"><Plus size={14} /> Add Deal</button>
        </form>
        <div className="table-shell">
          <table className="data-table">
            <thead><tr><th>Deal</th><th>Value</th><th>Stage</th></tr></thead>
            <tbody>
              {deals.map((d) => (
                <tr key={d.id}>
                  <td><strong>{d.title}</strong></td>
                  <td>${d.value_usd.toLocaleString()}</td>
                  <td>
                    <select className="input" style={{ width: 160 }} value={d.stage} onChange={(e) => moveDeal(d.id, e.target.value)}>
                      {STAGES.map((s) => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" style={{ marginBottom: 20 }}>
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}>Contacts & Lead Scoring ({contacts.length})</h2>
        <div className="table-shell">
          <table className="data-table">
            <thead><tr><th>Name</th><th>Email / Phone</th><th>Stage</th><th>Lead Score</th><th>Segment</th></tr></thead>
            <tbody>
              {contacts.map((c) => (
                <tr key={c.id}>
                  <td><strong>{c.name || "Unnamed"}</strong></td>
                  <td>{c.email || c.phone || "—"}</td>
                  <td><span className="pill">{c.lifecycle_stage}</span></td>
                  <td>{c.lead_score}/100</td>
                  <td>{c.segment || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}><CheckSquare size={15} style={{ marginRight: 6 }} /> Follow-Up Tasks</h2>
        <form onSubmit={addTask} style={{ display: "flex", gap: 8, marginBottom: 12 }}>
          <input className="input" style={{ flex: 1 }} value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} placeholder="New follow-up task…" required />
          <button type="submit" className="button primary"><Plus size={14} /> Add Task</button>
        </form>
        {tasks.map((t) => (
          <label key={t.id} style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 0", fontSize: 13 }}>
            <input type="checkbox" checked={t.status === "done"} onChange={() => api(`/crm/tasks/${t.id}`, { method: "PATCH" }).then(load)} />
            <span style={{ textDecoration: t.status === "done" ? "line-through" : undefined }}>{t.title}</span>
          </label>
        ))}
      </section>
    </div>
  );
}
