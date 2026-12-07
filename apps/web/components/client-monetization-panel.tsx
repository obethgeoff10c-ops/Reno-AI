"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { Camera, CheckCircle2, Circle, DollarSign, Rocket, Save } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useToast } from "@/components/toast";

type Onboarding = { completed: number; total: number; pct: number; steps: { key: string; done: boolean }[] };
type RoiReport = {
  conversations: number;
  resolved: number;
  resolution_pct: number;
  leads: number;
  bookings: number;
  plan_name: string;
  markup_pct: number;
  monthly_spend_cap_usd: number;
  raw_cost_usd: number;
  reseller_price_usd: number;
  margin_usd: number;
};
type Snapshot = { id: string; name: string; description: string; created_at: string };

const STEP_LABELS: Record<string, string> = {
  create_agent: "Create an AI agent",
  add_knowledge: "Upload knowledge or Q&A",
  connect_channel: "Connect a messaging or web channel",
  publish_agent: "Publish agent live",
};

export function ClientMonetizationPanel({ clientId }: { clientId: string }) {
  const toast = useToast();
  const [onboarding, setOnboarding] = useState<Onboarding | null>(null);
  const [roi, setRoi] = useState<RoiReport | null>(null);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [snapName, setSnapName] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [o, r, s] = await Promise.all([
      api<Onboarding>(`/clients/${clientId}/onboarding`).catch(() => null),
      api<RoiReport>(`/clients/${clientId}/roi-report`).catch(() => null),
      api<Snapshot[]>("/snapshots").catch(() => []),
    ]);
    setOnboarding(o);
    setRoi(r);
    setSnapshots(s);
  }, [clientId]);

  useEffect(() => {
    load();
  }, [load]);

  async function saveBilling(e: FormEvent) {
    e.preventDefault();
    if (!roi) return;
    setBusy(true);
    try {
      await api(`/clients/${clientId}/billing`, {
        method: "PUT",
        body: JSON.stringify({
          plan_name: roi.plan_name,
          markup_pct: roi.markup_pct,
          monthly_spend_cap_usd: roi.monthly_spend_cap_usd,
        }),
      });
      toast.success("Client billing plan saved.");
      load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function saveSnapshot(e: FormEvent) {
    e.preventDefault();
    if (!snapName.trim()) return;
    setBusy(true);
    try {
      const created = await api<Snapshot>(`/clients/${clientId}/snapshot`, {
        method: "POST",
        body: JSON.stringify({ name: snapName.trim() }),
      });
      setSnapshots((prev) => [created, ...prev]);
      setSnapName("");
      toast.success("Client snapshot saved.");
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function applySnapshot(snapshotId: string) {
    setBusy(true);
    try {
      const res = await api<{ created_agents: number }>(`/snapshots/${snapshotId}/apply`, {
        method: "POST",
        body: JSON.stringify({ target_client_ids: [clientId] }),
      });
      toast.success(`Applied snapshot (${res.created_agents} agents created).`);
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="knowledge-stack" style={{ marginTop: 24 }}>
      {onboarding && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h3><Rocket size={16} /> Onboarding Checklist ({onboarding.pct}%)</h3>
              <p>{onboarding.completed} of {onboarding.total} steps completed</p>
            </div>
          </div>
          <div className="documents-list">
            {onboarding.steps.map((s) => (
              <div className="document-row" key={s.key}>
                {s.done ? <CheckCircle2 size={16} /> : <Circle size={16} />}
                <strong>{STEP_LABELS[s.key] || s.key}</strong>
              </div>
            ))}
          </div>
        </section>
      )}

      {roi && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h3><DollarSign size={16} /> ROI & Reseller Billing</h3>
              <p>{roi.conversations} conversations ({roi.resolution_pct}% resolved) · {roi.leads} leads · {roi.bookings} bookings</p>
            </div>
          </div>
          <form onSubmit={saveBilling} style={{ display: "grid", gap: 10 }}>
            <div className="form-grid">
              <div><small>Raw AI Cost</small><strong>${roi.raw_cost_usd.toFixed(2)}</strong></div>
              <div><small>Reseller Price</small><strong>${roi.reseller_price_usd.toFixed(2)}</strong></div>
              <div><small>Margin</small><strong>${roi.margin_usd.toFixed(2)}</strong></div>
            </div>
            <div className="form-grid">
              <label>Plan Name<input value={roi.plan_name} onChange={(e) => setRoi({ ...roi, plan_name: e.target.value })} /></label>
              <label>Markup %<input type="number" min={0} max={500} value={roi.markup_pct} onChange={(e) => setRoi({ ...roi, markup_pct: Number(e.target.value) || 0 })} /></label>
              <label>Monthly Spend Cap ($)<input type="number" min={0} value={roi.monthly_spend_cap_usd} onChange={(e) => setRoi({ ...roi, monthly_spend_cap_usd: Number(e.target.value) || 0 })} /></label>
            </div>
            <button type="submit" className="button secondary align-start" disabled={busy}><Save size={15} /> Save Billing</button>
          </form>
        </section>
      )}

      <section className="panel">
        <div className="panel-head">
          <div>
            <h3><Camera size={16} /> Client Snapshots</h3>
            <p>Save this client&apos;s agents as a reusable template or apply an existing snapshot.</p>
          </div>
        </div>
        <form onSubmit={saveSnapshot} style={{ display: "flex", gap: 8, marginBottom: 12 }}>
          <input value={snapName} onChange={(e) => setSnapName(e.target.value)} placeholder="Snapshot name (e.g. Dental Clinic Base)" style={{ flex: 1 }} required />
          <button type="submit" className="button secondary" disabled={busy}>Save Snapshot</button>
        </form>
        <div className="documents-list">
          {snapshots.slice(0, 6).map((s) => (
            <div className="document-row" key={s.id}>
              <div>
                <strong>{s.name}</strong>
                <small>{new Date(s.created_at).toLocaleDateString()}</small>
              </div>
              <button type="button" className="button ghost" disabled={busy} onClick={() => applySnapshot(s.id)}>Apply to Client</button>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
