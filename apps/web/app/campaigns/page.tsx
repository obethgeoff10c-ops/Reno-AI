"use client";

import { FormEvent, useEffect, useState } from "react";
import { CheckCircle2, Megaphone, Plus, Sparkles } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { PageHead } from "@/components/ui";
import { useToast } from "@/components/toast";
import type { Agent, MarketingCampaignItem } from "@/types";

export default function CampaignsPage() {
  const toast = useToast();
  const [campaigns, setCampaigns] = useState<MarketingCampaignItem[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [name, setName] = useState("");
  const [type, setType] = useState("outreach");
  const [channel, setChannel] = useState("email");
  const [agentId, setAgentId] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const [c, a] = await Promise.all([
      api<MarketingCampaignItem[]>("/campaigns").catch(() => []),
      api<Agent[]>("/agents").catch(() => []),
    ]);
    setCampaigns(c);
    setAgents(a);
    if (a.length && !agentId) setAgentId(a[0].id);
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const createCampaign = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await api("/campaigns", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), campaign_type: type, channel, agent_id: agentId || null }),
      });
      setName("");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const generateCopy = async (id: string) => {
    setBusy(true);
    try {
      await api(`/campaigns/${id}/generate-copy`, { method: "POST" });
      toast.success("AI outreach copy generated");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const approveCampaign = async (id: string) => {
    try {
      await api(`/campaigns/${id}/approve`, { method: "POST", body: JSON.stringify({ consent_confirmed: true }) });
      toast.success("Campaign approved with recipient consent confirmed");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  return (
    <div className="page">
      <PageHead eyebrow="AI Marketing" title="Sales & Marketing Automation" description="Create AI-assisted outreach, follow-up, appointment, and abandoned-cart campaigns with explicit consent approval." />

      <section className="panel" style={{ marginBottom: 20 }}>
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}><Megaphone size={15} style={{ marginRight: 6 }} /> New Campaign</h2>
        <form onSubmit={createCampaign} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input className="input" style={{ flex: "1 1 200px" }} value={name} onChange={(e) => setName(e.target.value)} placeholder="Campaign name" required />
          <select className="input" style={{ width: 160 }} value={type} onChange={(e) => setType(e.target.value)}>
            <option value="outreach">Outreach</option>
            <option value="follow_up">Follow-up</option>
            <option value="appointment">Appointment Booking</option>
            <option value="abandoned_cart">Abandoned Cart</option>
          </select>
          <select className="input" style={{ width: 130 }} value={channel} onChange={(e) => setChannel(e.target.value)}>
            <option value="email">Email</option>
            <option value="whatsapp">WhatsApp</option>
            <option value="sms">SMS</option>
          </select>
          <select className="input" style={{ width: 180 }} value={agentId} onChange={(e) => setAgentId(e.target.value)}>
            <option value="">Select AI Agent</option>
            {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
          <button type="submit" className="button primary" disabled={busy}><Plus size={14} /> Create</button>
        </form>
      </section>

      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {campaigns.map((c) => (
          <article key={c.id} className="panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <div>
                <strong style={{ fontSize: 15 }}>{c.name}</strong>
                <div style={{ fontSize: 12, color: "var(--muted)" }}>{c.campaign_type} · {c.channel} · Sent: {c.sent_count}</div>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <span className="pill">{c.status}</span>
                <button type="button" className="button secondary" onClick={() => generateCopy(c.id)} disabled={busy}>
                  <Sparkles size={13} /> Generate AI Copy
                </button>
                {c.status !== "approved" && (
                  <button type="button" className="button primary" onClick={() => approveCampaign(c.id)}>
                    <CheckCircle2 size={13} /> Confirm Consent & Approve
                  </button>
                )}
              </div>
            </div>
            {c.body_template && <pre style={{ margin: 0, fontSize: 12, whiteSpace: "pre-wrap", color: "var(--muted)" }}>{c.body_template}</pre>}
          </article>
        ))}
      </div>
    </div>
  );
}
