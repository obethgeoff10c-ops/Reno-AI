"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { Cpu, KeyRound, MessageSquare, Plug, Plus, Settings, Trash2 } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { PROVIDERS } from "@/lib/providers";
import { Modal, PageHead } from "@/components/ui";
import { useToast } from "@/components/toast";
import type { BusinessIntegrationItem, OmnichannelConnectorItem, Provider } from "@/types";

type HealthSummary = {
  lines: { id: string; type: string; label: string; status: string; healthy: boolean }[];
  total_lines: number;
  healthy_lines: number;
  dead_letter_count: number;
  opted_out_contacts: number;
};

type DeadLetterItem = { id: string; channel_type: string; last_error: string | null; attempts: number };

export default function IntegrationsPage() {
  const { t } = useLanguage();
  const toast = useToast();
  const [providers, setProviders] = useState<Provider[]>([]);
  const [hub, setHub] = useState<BusinessIntegrationItem[]>([]);
  const [connectors, setConnectors] = useState<OmnichannelConnectorItem[]>([]);
  const [connecting, setConnecting] = useState<BusinessIntegrationItem | null>(null);
  const [credToken, setCredToken] = useState("");
  const [credExtra, setCredExtra] = useState("");
  const [busy, setBusy] = useState(false);

  const [connOpen, setConnOpen] = useState(false);
  const [connType, setConnType] = useState<"email" | "slack" | "teams" | "sms">("slack");
  const [connName, setConnName] = useState("");
  const [connSecret, setConnSecret] = useState("");

  const load = async () => {
    const [p, h, c] = await Promise.all([
      api<Provider[]>("/providers"),
      api<BusinessIntegrationItem[]>("/integrations-hub").catch(() => []),
      api<OmnichannelConnectorItem[]>("/omnichannel/connectors").catch(() => []),
    ]);
    setProviders(p);
    setHub(h);
    setConnectors(c);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const handleConnectHub = async (e: FormEvent) => {
    e.preventDefault();
    if (!connecting) return;
    setBusy(true);
    try {
      const credentials =
        connecting.auth_type === "webhook"
          ? { webhook_url: credToken.trim() }
          : connecting.provider === "shopify"
          ? { api_key: credToken.trim(), shop_domain: credExtra.trim() }
          : connecting.provider === "wordpress"
          ? { api_key: credToken.trim(), site_url: credExtra.trim() }
          : { api_key: credToken.trim(), instance_url: credExtra.trim() };
      await api(`/integrations-hub/${connecting.provider}/connect`, {
        method: "POST",
        body: JSON.stringify({ credentials }),
      });
      toast.success(`${connecting.label} verified and connected`);
      setConnecting(null);
      setCredToken("");
      setCredExtra("");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const disconnectHub = async (provider: string) => {
    await api(`/integrations-hub/${provider}`, { method: "DELETE" });
    await load();
  };

  const handleCreateConnector = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const config =
        connType === "slack"
          ? { bot_token: connSecret.trim() }
          : connType === "teams"
          ? { webhook_url: connSecret.trim() }
          : { account_sid: connSecret.trim(), auth_token: credExtra.trim() };
      await api("/omnichannel/connectors", {
        method: "POST",
        body: JSON.stringify({ channel_type: connType, name: connName.trim(), config }),
      });
      toast.success("Channel verified and connected");
      setConnOpen(false);
      setConnName("");
      setConnSecret("");
      setCredExtra("");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <PageHead
        eyebrow={t("integrations.eyebrow")}
        title={t("integrations.title")}
        description={t("integrations.description")}
        action={
          <div style={{ display: "flex", gap: 8 }}>
            <button type="button" className="button primary" onClick={() => setConnOpen(true)}>
              <Plus size={15} /> Connect Channel
            </button>
            <Link href="/settings" className="button secondary">
              <Settings size={16} strokeWidth={1.5} /> {t("integrations.manageKeys")}
            </Link>
          </div>
        }
      />

      <section className="section-block" style={{ marginTop: 0 }}>
        <div className="section-heading">
          <div>
            <h2>Business Integrations Hub</h2>
            <p>Connect external SaaS platforms. Integrations only show as Connected after live API verification succeeds.</p>
          </div>
        </div>
        <div className="connection-list">
          {hub.map((item) => (
            <div className="connection-card" key={item.provider}>
              <span className="connection-icon"><Plug size={18} strokeWidth={1.5} /></span>
              <div className="connection-main">
                <div>
                  <h3>{item.label}</h3>
                  <span className={item.status === "connected" ? "pill green" : "pill"}>
                    {item.status === "connected" ? "Connected" : item.requires_external_oauth ? "Requires OAuth Config" : "Disconnected"}
                  </span>
                </div>
                <p>{item.account_label || item.last_error || `${item.category} · ${item.auth_type}`}</p>
              </div>
              <div className="connection-actions">
                {item.status === "connected" ? (
                  <button type="button" className="button secondary small" onClick={() => disconnectHub(item.provider)}>Disconnect</button>
                ) : (
                  <button type="button" className="button secondary small" onClick={() => setConnecting(item)}>Connect</button>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="section-block">
        <div className="section-heading">
          <div>
            <h2>Omnichannel Connectors (Email, Slack, MS Teams, SMS)</h2>
            <p>Verified messaging channels alongside WhatsApp, Instagram, Messenger, Telegram, Web Chat, and Voice.</p>
          </div>
        </div>
        {connectors.length ? (
          <div className="table-shell">
            <table className="data-table">
              <thead><tr><th>Channel</th><th>Name</th><th>Status</th><th /></tr></thead>
              <tbody>
                {connectors.map((c) => (
                  <tr key={c.id}>
                    <td><span className="pill"><MessageSquare size={12} style={{ marginRight: 4 }} /> {c.channel_type}</span></td>
                    <td><strong>{c.name}</strong></td>
                    <td><span className="pill green">{c.status}</span></td>
                    <td style={{ textAlign: "right" }}>
                      <button type="button" className="button secondary" onClick={() => api(`/omnichannel/connectors/${c.id}`, { method: "DELETE" }).then(load)}>
                        <Trash2 size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p style={{ fontSize: 13, color: "var(--muted)" }}>No additional omnichannel connectors verified yet.</p>}
      </section>

      <section className="section-block">
        <div className="section-heading">
          <div>
            <h2>{t("integrations.providersHeading")}</h2>
            <p>{t("integrations.providersCopy")}</p>
          </div>
        </div>
        <div className="connection-list">
          {PROVIDERS.map((preset) => {
            const state = providers.find((p) => p.provider === preset.id);
            const configured = Boolean(state?.configured);
            return (
              <div className="connection-card" key={preset.id}>
                <span className="connection-icon"><Cpu size={18} strokeWidth={1.5} /></span>
                <div className="connection-main">
                  <div>
                    <h3>{preset.label}</h3>
                    <span className={configured ? "pill green" : "pill"}>{configured ? t("integrations.connected") : t("integrations.notConfigured")}</span>
                  </div>
                  <p>{state?.api_key_masked || t("integrations.keyHint")}</p>
                </div>
                <div className="connection-actions">
                  <Link href="/settings" className="button secondary small"><KeyRound size={14} strokeWidth={1.5} /> {t("common.configure")}</Link>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {connecting && (
        <Modal open title={`Connect ${connecting.label}`} onClose={() => setConnecting(null)}>
          <form onSubmit={handleConnectHub} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <label className="field">
              <span>{connecting.auth_type === "webhook" ? "Webhook URL" : connecting.auth_type === "oauth2" ? "OAuth Access Token" : "API Key / Token"}</span>
              <input className="input" value={credToken} onChange={(e) => setCredToken(e.target.value)} required />
            </label>
            {(connecting.provider === "shopify" || connecting.provider === "wordpress" || connecting.provider === "salesforce" || connecting.provider === "zoho_crm") && (
              <label className="field">
                <span>{connecting.provider === "shopify" ? "Shop Domain (e.g. store.myshopify.com)" : "Site / Instance URL"}</span>
                <input className="input" value={credExtra} onChange={(e) => setCredExtra(e.target.value)} required />
              </label>
            )}
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" className="button secondary" onClick={() => setConnecting(null)}>{t("common.cancel")}</button>
              <button type="submit" className="button primary" disabled={busy}>{busy ? "Verifying…" : "Verify & Connect"}</button>
            </div>
          </form>
        </Modal>
      )}

      {connOpen && (
        <Modal open title="Connect Omnichannel Channel" onClose={() => setConnOpen(false)}>
          <form onSubmit={handleCreateConnector} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <label className="field">
              <span>Channel Type</span>
              <select className="input" value={connType} onChange={(e) => setConnType(e.target.value as typeof connType)}>
                <option value="slack">Slack Bot</option>
                <option value="teams">Microsoft Teams Webhook</option>
                <option value="sms">Twilio SMS</option>
                <option value="email">Email (SMTP)</option>
              </select>
            </label>
            <label className="field"><span>Channel Name</span><input className="input" value={connName} onChange={(e) => setConnName(e.target.value)} required /></label>
            <label className="field">
              <span>{connType === "teams" ? "Webhook URL" : connType === "sms" ? "Twilio Account SID" : "Bot Token / Username"}</span>
              <input className="input" value={connSecret} onChange={(e) => setConnSecret(e.target.value)} required />
            </label>
            {connType === "sms" && (
              <label className="field"><span>Twilio Auth Token</span><input className="input" value={credExtra} onChange={(e) => setCredExtra(e.target.value)} required /></label>
            )}
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" className="button secondary" onClick={() => setConnOpen(false)}>{t("common.cancel")}</button>
              <button type="submit" className="button primary" disabled={busy}>{busy ? "Verifying…" : "Verify & Connect"}</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
