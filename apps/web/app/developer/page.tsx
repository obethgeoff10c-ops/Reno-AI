"use client";

import { FormEvent, useEffect, useState } from "react";
import { Check, Code2, Copy, KeyRound, Plus, Power, Trash2 } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { Alert, EmptyState, PageHead } from "@/components/ui";
import { TableSkeleton } from "@/components/skeleton";
import { useToast } from "@/components/toast";
import type { ApiKeyItem, DeveloperUsage } from "@/types";

export default function DeveloperPage() {
  const { t } = useLanguage();
  const toast = useToast();
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [usage, setUsage] = useState<DeveloperUsage | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [newToken, setNewToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const load = async () => {
    const [k, u] = await Promise.all([
      api<ApiKeyItem[]>("/developer/keys"),
      api<DeveloperUsage>("/developer/usage"),
    ]);
    setKeys(k);
    setUsage(u);
  };

  useEffect(() => {
    load().catch(() => {}).finally(() => setLoaded(true));
  }, []);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      const created = await api<ApiKeyItem>("/developer/keys", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), scopes: ["read", "write"] }),
      });
      setNewToken(created.token || null);
      setName("");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const toggleKey = async (item: ApiKeyItem) => {
    try {
      await api(`/developer/keys/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_enabled: !item.is_enabled }),
      });
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  const deleteKey = async (item: ApiKeyItem) => {
    try {
      await api(`/developer/keys/${item.id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  const copyToken = () => {
    if (!newToken) return;
    navigator.clipboard.writeText(newToken).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  return (
    <div className="page">
      <PageHead
        eyebrow={t("platform.developer.eyebrow")}
        title={t("platform.developer.title")}
        description={t("platform.developer.description")}
      />

      <section className="metrics-grid" style={{ marginBottom: 20 }}>
        <article className="metric-card">
          <div className="metric-card-head"><small>{t("platform.developer.requests")}</small><span className="live-dot" /></div>
          <strong>{usage ? usage.total_requests.toLocaleString() : "—"}</strong>
          <p>{usage ? `${usage.active_api_keys} active keys · ${usage.active_webhooks} webhooks` : ""}</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head"><small>{t("platform.developer.inputTokens")}</small></div>
          <strong>{usage ? usage.total_input_tokens.toLocaleString() : "—"}</strong>
          <p>Prompt & context</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head"><small>{t("platform.developer.outputTokens")}</small></div>
          <strong>{usage ? usage.total_output_tokens.toLocaleString() : "—"}</strong>
          <p>Completions</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head"><small>{t("platform.developer.estimatedCost")}</small></div>
          <strong>{usage ? `$${usage.total_cost_usd.toFixed(4)}` : "—"}</strong>
          <p>USD total</p>
        </article>
      </section>

      {newToken && (
        <Alert tone="success" style={{ marginBottom: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
            <div>
              <strong>{t("platform.developer.keyCreated")}</strong>
              <div style={{ fontFamily: "monospace", fontSize: 13, marginTop: 4 }}>{newToken}</div>
            </div>
            <button type="button" className="button secondary" onClick={copyToken}>
              {copied ? <Check size={14} /> : <Copy size={14} />} {copied ? t("common.copied") : "Copy"}
            </button>
          </div>
        </Alert>
      )}

      <section className="panel" style={{ marginBottom: 20 }}>
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}>{t("platform.developer.keysTitle")}</h2>
        <form onSubmit={handleCreate} style={{ display: "flex", gap: 10, marginBottom: 16, flexWrap: "wrap" }}>
          <input
            className="input"
            style={{ flex: "1 1 240px" }}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={t("platform.developer.keyName")}
            required
          />
          <button type="submit" className="button primary" disabled={busy}>
            <Plus size={15} /> {t("platform.developer.createKey")}
          </button>
        </form>

        {!loaded ? (
          <TableSkeleton columns={4} />
        ) : !keys.length ? (
          <EmptyState icon={<KeyRound size={20} />} title="No API keys yet" body="Create an API key to authenticate REST API requests." />
        ) : (
          <div className="table-shell">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Prefix</th>
                  <th>Scopes</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {keys.map((k) => (
                  <tr key={k.id}>
                    <td><strong>{k.name}</strong></td>
                    <td><code>{k.key_prefix}…</code></td>
                    <td>{k.scopes.join(", ")}</td>
                    <td><span className="pill">{k.is_enabled ? t("common.active") : t("common.inactive")}</span></td>
                    <td style={{ textAlign: "right", display: "flex", gap: 6, justifyContent: "flex-end" }}>
                      <button type="button" className="button secondary" onClick={() => toggleKey(k)} title="Toggle">
                        <Power size={14} />
                      </button>
                      <button type="button" className="button secondary" onClick={() => deleteKey(k)} title={t("platform.developer.revoke")}>
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel">
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
          <Code2 size={18} />
          <h2 style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>{t("platform.developer.docsTitle")}</h2>
        </div>
        <p style={{ margin: "0 0 14px", fontSize: 13, color: "var(--muted)" }}>{t("platform.developer.docsSubtitle")}</p>
        <pre style={{ background: "var(--bg-subtle, #0f172a)", color: "#e2e8f0", padding: 16, borderRadius: 8, fontSize: 12, overflowX: "auto", margin: 0 }}>
{`# List your agency's AI agents
curl -X GET https://your-domain.com/api/v1/agents \\
  -H "Authorization: Bearer rno_YOUR_API_KEY"

# Send a message to an agent (with RAG, Tools & Memory)
curl -X POST https://your-domain.com/api/v1/agents/{agent_id}/chat \\
  -H "Authorization: Bearer rno_YOUR_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "message": "What are your enterprise pricing tiers?",
    "contact_identifier": "user_123"
  }'`}
        </pre>
      </section>
    </div>
  );
}
