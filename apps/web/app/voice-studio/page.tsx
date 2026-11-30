"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Mic, Phone, Plus, Settings } from "lucide-react";
import { api } from "@/lib/api";
import { EmptyState, PageHead, StatusBadge } from "@/components/ui";
import type { Agent, PhoneLine } from "@/types";

export default function VoiceStudioPage() {
  const [voiceAgents, setVoiceAgents] = useState<Agent[]>([]);
  const [lines, setLines] = useState<PhoneLine[]>([]);

  useEffect(() => {
    Promise.all([
      api<Agent[]>("/agents").then((ags) => setVoiceAgents(ags.filter((a) => a.kind === "voice"))),
      api<PhoneLine[]>("/phone/lines").then(setLines).catch(() => {}),
    ]).catch(() => {});
  }, []);

  return (
    <div className="page">
      <PageHead
        eyebrow="Voice AI"
        title="AI Voice Agent Studio"
        description="Build and monitor real-time voice agents, phone lines, call transcripts, summaries, and human call transfers."
        action={
          <div style={{ display: "flex", gap: 8 }}>
            <Link href="/settings/phone" className="button secondary"><Settings size={15} /> Telephony Keys</Link>
            <Link href="/agents/new?kind=voice" className="button primary"><Plus size={15} /> New Voice Agent</Link>
          </div>
        }
      />

      <section className="metrics-grid" style={{ marginBottom: 20 }}>
        <article className="metric-card"><div className="metric-card-head"><small>Voice Agents</small><span className="live-dot" /></div><strong>{voiceAgents.length}</strong><p>{voiceAgents.filter((a) => a.is_active).length} active</p></article>
        <article className="metric-card"><div className="metric-card-head"><small>Phone Lines</small></div><strong>{lines.length}</strong><p>{lines.filter((l) => l.status === "connected").length} connected</p></article>
      </section>

      <section className="panel" style={{ marginBottom: 20 }}>
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}><Mic size={15} style={{ marginRight: 6 }} /> Voice Agents</h2>
        {voiceAgents.length ? (
          <div className="table-shell">
            <table className="data-table">
              <thead><tr><th>Agent</th><th>Voice</th><th>Transfer Number</th><th>Status</th><th /></tr></thead>
              <tbody>
                {voiceAgents.map((a) => (
                  <tr key={a.id}>
                    <td><Link href={`/agents/${a.id}/voice`} className="table-link"><strong>{a.name}</strong></Link></td>
                    <td>{a.voice_name || a.voice_id || "Default"}</td>
                    <td>{a.transfer_number || "Not set"}</td>
                    <td><StatusBadge active={a.is_active} /></td>
                    <td style={{ textAlign: "right" }}><Link href={`/agents/${a.id}/voice`} className="button secondary">Configure</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <EmptyState icon={<Phone size={20} />} title="No voice agents yet" body="Create a voice agent to handle inbound and outbound phone calls with AI." />}
      </section>

      <section className="panel">
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}>Connected Phone Lines ({lines.length})</h2>
        {lines.length ? (
          <div className="table-shell">
            <table className="data-table">
              <thead><tr><th>Number</th><th>Provider</th><th>Status</th></tr></thead>
              <tbody>
                {lines.map((l) => (
                  <tr key={l.id}>
                    <td><strong>{l.phone_number}</strong></td>
                    <td>{l.provider}</td>
                    <td><span className={l.status === "connected" ? "pill green" : "pill"}>{l.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>Configure ElevenLabs and Twilio/Telnyx under Settings to provision phone lines.</p>}
      </section>
    </div>
  );
}
