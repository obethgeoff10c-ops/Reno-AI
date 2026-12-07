"use client";

import { useEffect, useState } from "react";
import { KeyRound, ShieldAlert, ShoppingBag, Webhook } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useToast } from "@/components/toast";
import { EmptyState, PageHead, StatusBadge } from "@/components/ui";
import type { Client } from "@/types";

type Tab = "keys" | "webhooks" | "privacy" | "abuse" | "orders";

interface ApiKeyItem {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  is_active: boolean;
  created_at: string;
}

interface WebhookItem {
  id: string;
  url: string;
  events: string[];
  is_active: boolean;
}

interface DeliveryItem {
  id: string;
  webhook_id: string;
  event_type: string;
  status_code: number | null;
  status: string;
  created_at: string;
}

interface AbuseItem {
  id: string;
  event_type: string;
  severity: string;
  created_at: string;
}

interface OrderItem {
  id: string;
  customer_name: string;
  currency: string;
  total_amount: number;
  payment_provider: string;
  payment_link: string;
  status: string;
}

export default function TrustPage() {
  const toast = useToast();
  const [tab, setTab] = useState<Tab>("keys");
  const [clients, setClients] = useState<Client[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKeyItem[]>([]);
  const [webhooks, setWebhooks] = useState<WebhookItem[]>([]);
  const [deliveries, setDeliveries] = useState<DeliveryItem[]>([]);
  const [abuseEvents, setAbuseEvents] = useState<AbuseItem[]>([]);
  const [orders, setOrders] = useState<OrderItem[]>([]);

  const [keyName, setKeyName] = useState("Production server");
  const [newKeySecret, setNewKeySecret] = useState("");
  const [webhookUrl, setWebhookUrl] = useState("https://example.com/webhooks/reno");
  const [selectedClientId, setSelectedClientId] = useState("");
  const [retentionDays, setRetentionDays] = useState("365");
  const [orderCustomer, setOrderCustomer] = useState("Aarav Sharma");
  const [orderAmount, setOrderAmount] = useState("1499");
  const [orderProvider, setOrderProvider] = useState("upi");

  async function loadAll() {
    const [cl, ks, wh, dl, ab, ord] = await Promise.all([
      api<Client[]>("/clients").catch(() => []),
      api<ApiKeyItem[]>("/phase9/api-keys").catch(() => []),
      api<WebhookItem[]>("/phase9/webhooks").catch(() => []),
      api<DeliveryItem[]>("/phase9/webhooks/deliveries").catch(() => []),
      api<AbuseItem[]>("/phase9/abuse-events").catch(() => []),
      api<OrderItem[]>("/phase9/orders").catch(() => []),
    ]);
    setClients(cl);
    if (cl.length > 0 && !selectedClientId) setSelectedClientId(cl[0].id);
    setApiKeys(ks);
    setWebhooks(wh);
    setDeliveries(dl);
    setAbuseEvents(ab);
    setOrders(ord);
  }

  useEffect(() => {
    void loadAll();
  }, []);

  async function handleCreateKey(e: React.FormEvent) {
    e.preventDefault();
    try {
      const res = await api<{ api_key: string }>("/phase9/api-keys", {
        method: "POST",
        body: JSON.stringify({ name: keyName }),
      });
      setNewKeySecret(res.api_key);
      toast.success("API key created. Copy it now before leaving this page.");
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleRevokeKey(id: string) {
    try {
      await api(`/phase9/api-keys/${id}`, { method: "DELETE" });
      toast.success("API key revoked");
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleCreateWebhook(e: React.FormEvent) {
    e.preventDefault();
    try {
      const res = await api<{ signing_secret: string }>("/phase9/webhooks", {
        method: "POST",
        body: JSON.stringify({ url: webhookUrl }),
      });
      toast.success(`Webhook added. Secret: ${res.signing_secret}`);
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleTestWebhook(id: string) {
    try {
      const res = await api<{ status: string; status_code: number | null }>(`/phase9/webhooks/${id}/test`, {
        method: "POST",
      });
      toast.success(`Delivery: ${res.status} (${res.status_code ?? "no response"})`);
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleSavePrivacy(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedClientId) return;
    try {
      await api(`/phase9/privacy/${selectedClientId}`, {
        method: "POST",
        body: JSON.stringify({ retention_days: Number(retentionDays) || 365, mask_pii_in_exports: true }),
      });
      toast.success("Privacy retention policy saved");
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  async function handleCreateOrder(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedClientId) return;
    try {
      await api("/phase9/orders", {
        method: "POST",
        body: JSON.stringify({
          client_id: selectedClientId,
          customer_name: orderCustomer,
          total_amount: Number(orderAmount) || 0,
          currency: "INR",
          payment_provider: orderProvider,
          items: [{ name: "Standard Package", qty: 1 }],
        }),
      });
      toast.success("Order and payment link created");
      void loadAll();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  return (
    <div className="page">
      <PageHead
        eyebrow="Scale & trust"
        title="API keys, webhooks, privacy & commerce"
        description="Manage scoped API credentials, HMAC-signed webhooks, GDPR/DPDP retention, abuse logs, and payment links."
      />

      <section className="metrics-grid">
        <article className="metric-card">
          <div className="metric-card-head">
            <small>Active API keys</small>
            <span className="live-dot" />
          </div>
          <strong>{apiKeys.filter((k) => k.is_active).length}</strong>
          <p>Scoped agency &amp; client keys</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head">
            <small>Configured webhooks</small>
            <span className="live-dot accent" />
          </div>
          <strong>{webhooks.length}</strong>
          <p>{deliveries.length} recent deliveries</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head">
            <small>Abuse events</small>
          </div>
          <strong>{abuseEvents.length}</strong>
          <p>Flood &amp; injection defense</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head">
            <small>Commerce orders</small>
          </div>
          <strong>{orders.length}</strong>
          <p>UPI, Razorpay &amp; Stripe links</p>
        </article>
      </section>

      <div className="tabs">
        <button type="button" className={tab === "keys" ? "active" : ""} onClick={() => setTab("keys")}>
          Public API keys <span>{apiKeys.length}</span>
        </button>
        <button type="button" className={tab === "webhooks" ? "active" : ""} onClick={() => setTab("webhooks")}>
          Webhooks <span>{webhooks.length}</span>
        </button>
        <button type="button" className={tab === "privacy" ? "active" : ""} onClick={() => setTab("privacy")}>
          Privacy (GDPR / DPDP)
        </button>
        <button type="button" className={tab === "abuse" ? "active" : ""} onClick={() => setTab("abuse")}>
          Abuse defense <span>{abuseEvents.length}</span>
        </button>
        <button type="button" className={tab === "orders" ? "active" : ""} onClick={() => setTab("orders")}>
          Commerce orders <span>{orders.length}</span>
        </button>
      </div>

      {tab === "keys" && (
        <section className="panel">
          <div className="panel-head">
            <form onSubmit={handleCreateKey} style={{ display: "flex", gap: 10, width: "100%", flexWrap: "wrap" }}>
              <input value={keyName} onChange={(e) => setKeyName(e.target.value)} placeholder="Key name" style={{ flex: 1, minWidth: 200 }} />
              <button type="submit" className="button primary">
                <KeyRound size={15} strokeWidth={1.5} /> Generate API key
              </button>
            </form>
          </div>
          {newKeySecret && (
            <div style={{ margin: "0 24px 16px", padding: 12, borderRadius: 8, background: "var(--surface-2)", border: "1px solid var(--line)", fontFamily: "var(--mono)", fontSize: 12 }}>
              {newKeySecret}
            </div>
          )}
          {apiKeys.length === 0 ? (
            <EmptyState icon={<KeyRound size={18} strokeWidth={1.5} />} title="No API keys yet" description="Generate a scoped key to integrate external systems." />
          ) : (
            <div className="documents-list">
              {apiKeys.map((k) => (
                <div key={k.id} className="document-row">
                  <div>
                    <strong>{k.name}</strong>
                    <p style={{ margin: "2px 0 0", fontFamily: "var(--mono)", fontSize: 12, color: "var(--muted)" }}>
                      {k.key_prefix}...
                    </p>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <StatusBadge active={k.is_active} />
                    {k.is_active && (
                      <button type="button" className="button ghost" onClick={() => void handleRevokeKey(k.id)}>
                        Revoke
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "webhooks" && (
        <div className="two-column">
          <section className="panel">
            <div className="panel-head">
              <form onSubmit={handleCreateWebhook} style={{ display: "flex", gap: 10, width: "100%", flexWrap: "wrap" }}>
                <input value={webhookUrl} onChange={(e) => setWebhookUrl(e.target.value)} placeholder="https://example.com/webhooks/reno" style={{ flex: 1, minWidth: 200 }} />
                <button type="submit" className="button primary">
                  <Webhook size={15} strokeWidth={1.5} /> Add webhook
                </button>
              </form>
            </div>
            <div className="documents-list">
              {webhooks.map((w) => (
                <div key={w.id} className="document-row">
                  <div>
                    <strong>{w.url}</strong>
                    <p style={{ margin: "2px 0 0", fontSize: 12, color: "var(--muted)" }}>{w.events.join(", ")}</p>
                  </div>
                  <button type="button" className="button secondary" onClick={() => void handleTestWebhook(w.id)}>
                    Send test
                  </button>
                </div>
              ))}
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2 style={{ margin: 0, fontSize: 16 }}>Recent deliveries</h2>
            </div>
            <div className="documents-list">
              {deliveries.length === 0 ? (
                <p style={{ padding: 20, margin: 0, fontSize: 13, color: "var(--muted)" }}>No deliveries yet.</p>
              ) : (
                deliveries.slice(0, 10).map((d) => (
                  <div key={d.id} className="document-row">
                    <span>{d.event_type}</span>
                    <span className="pill">
                      {d.status} ({d.status_code ?? "—"})
                    </span>
                  </div>
                ))
              )}
            </div>
          </section>
        </div>
      )}

      {tab === "privacy" && (
        <section className="panel" style={{ padding: 24, maxWidth: 520 }}>
          <h2 style={{ margin: "0 0 14px", fontSize: 16 }}>Client retention &amp; compliance</h2>
          <form onSubmit={handleSavePrivacy} style={{ display: "grid", gap: 12 }}>
            <select value={selectedClientId} onChange={(e) => setSelectedClientId(e.target.value)}>
              {clients.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <div>
              <label style={{ fontSize: 12, color: "var(--muted)" }}>Data retention (days)</label>
              <input type="number" value={retentionDays} onChange={(e) => setRetentionDays(e.target.value)} />
            </div>
            <button type="submit" className="button primary">
              Save privacy policy
            </button>
          </form>
        </section>
      )}

      {tab === "abuse" && (
        <section className="panel">
          {abuseEvents.length === 0 ? (
            <EmptyState
              icon={<ShieldAlert size={18} strokeWidth={1.5} />}
              title="No abuse events logged"
              description="Spam floods, rate-limit trips, and prompt-injection attempts will be recorded here."
            />
          ) : (
            <div className="documents-list">
              {abuseEvents.map((ev) => (
                <div key={ev.id} className="document-row">
                  <strong>{ev.event_type}</strong>
                  <span className="pill">{ev.severity}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "orders" && (
        <section className="panel">
          <div className="panel-head">
            <form onSubmit={handleCreateOrder} style={{ display: "grid", gridTemplateColumns: "1fr 1fr 120px 110px auto", gap: 10, width: "100%" }}>
              <select value={selectedClientId} onChange={(e) => setSelectedClientId(e.target.value)}>
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              <input value={orderCustomer} onChange={(e) => setOrderCustomer(e.target.value)} placeholder="Customer name" />
              <input type="number" value={orderAmount} onChange={(e) => setOrderAmount(e.target.value)} placeholder="Amount" />
              <select value={orderProvider} onChange={(e) => setOrderProvider(e.target.value)}>
                <option value="upi">UPI</option>
                <option value="razorpay">Razorpay</option>
                <option value="stripe">Stripe</option>
              </select>
              <button type="submit" className="button primary">
                Create order
              </button>
            </form>
          </div>
          {orders.length === 0 ? (
            <EmptyState icon={<ShoppingBag size={18} strokeWidth={1.5} />} title="No commerce orders" description="Create an order to generate a UPI, Razorpay, or Stripe payment link." />
          ) : (
            <div className="documents-list">
              {orders.map((o) => (
                <div key={o.id} className="document-row">
                  <div style={{ minWidth: 0 }}>
                    <strong>
                      {o.customer_name || "Customer"} — <span style={{ fontFamily: "var(--mono)" }}>{o.currency} {o.total_amount}</span>
                    </strong>
                    <p style={{ margin: "2px 0 0", fontFamily: "var(--mono)", fontSize: 12, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {o.payment_link}
                    </p>
                  </div>
                  <span className="pill">{o.status}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
