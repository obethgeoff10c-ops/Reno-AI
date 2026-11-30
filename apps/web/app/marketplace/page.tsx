"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Search, Sparkles, Star, Store, Users } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { EmptyState, Modal, PageHead } from "@/components/ui";
import { TableSkeleton } from "@/components/skeleton";
import { useToast } from "@/components/toast";
import type { Agent, AgentTemplate, Client } from "@/types";

const ROLES = ["", "sales", "support", "marketing", "hr", "finance", "research", "education", "assistant", "custom"];

export default function MarketplacePage() {
  const { t } = useLanguage();
  const router = useRouter();
  const toast = useToast();
  const [templates, setTemplates] = useState<AgentTemplate[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [query, setQuery] = useState("");
  const [role, setRole] = useState("");

  const [installing, setInstalling] = useState<AgentTemplate | null>(null);
  const [clientId, setClientId] = useState("");
  const [agentName, setAgentName] = useState("");
  const [busy, setBusy] = useState(false);

  const [publishing, setPublishing] = useState(false);
  const [pubAgentId, setPubAgentId] = useState("");
  const [pubName, setPubName] = useState("");
  const [pubDesc, setPubDesc] = useState("");
  const [pubRole, setPubRole] = useState("custom");
  const [pubPublic, setPubPublic] = useState(false);

  const load = async () => {
    const params = new URLSearchParams();
    if (role) params.set("role", role);
    if (query.trim()) params.set("q", query.trim());
    const [tpls, cls, ags] = await Promise.all([
      api<AgentTemplate[]>(`/marketplace/templates?${params.toString()}`),
      api<Client[]>("/clients"),
      api<Agent[]>("/agents"),
    ]);
    setTemplates(tpls);
    setClients(cls);
    setAgents(ags);
    if (cls.length && !clientId) setClientId(cls[0].id);
    if (ags.length && !pubAgentId) setPubAgentId(ags[0].id);
  };

  useEffect(() => {
    load().catch(() => {}).finally(() => setLoaded(true));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [role]);

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    load().catch(() => {});
  };

  const handleInstall = async (e: FormEvent) => {
    e.preventDefault();
    if (!installing || !clientId) return;
    setBusy(true);
    try {
      const created = await api<{ agent_id: string; name: string }>(
        `/marketplace/templates/${installing.id}/install`,
        { method: "POST", body: JSON.stringify({ client_id: clientId, name: agentName.trim() || installing.name }) }
      );
      toast.success(t("platform.marketplace.installed"));
      setInstalling(null);
      router.push(`/agents/${created.agent_id}`);
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const handlePublish = async (e: FormEvent) => {
    e.preventDefault();
    if (!pubName.trim()) return;
    setBusy(true);
    try {
      await api<AgentTemplate>("/marketplace/templates", {
        method: "POST",
        body: JSON.stringify({
          name: pubName.trim(),
          description: pubDesc.trim(),
          role: pubRole,
          is_public: pubPublic,
          source_agent_id: pubAgentId || null,
        }),
      });
      toast.success(t("common.create"));
      setPublishing(false);
      setPubName("");
      setPubDesc("");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  const handleRate = async (tplId: string, rating: number) => {
    try {
      await api(`/marketplace/templates/${tplId}/reviews`, {
        method: "POST",
        body: JSON.stringify({ rating, comment: "" }),
      });
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  return (
    <div className="page">
      <PageHead
        eyebrow={t("platform.marketplace.eyebrow")}
        title={t("platform.marketplace.title")}
        description={t("platform.marketplace.description")}
        action={
          <button type="button" className="button primary" onClick={() => setPublishing(true)} disabled={!agents.length}>
            <Plus size={16} strokeWidth={1.5} /> {t("platform.marketplace.publishBtn")}
          </button>
        }
      />

      <div className="panel" style={{ marginBottom: 20 }}>
        <form onSubmit={handleSearch} style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
          <div style={{ flex: "1 1 260px", position: "relative" }}>
            <Search size={15} style={{ position: "absolute", left: 12, top: "50%", transform: "translateY(-50%)", opacity: 0.5 }} />
            <input
              className="input"
              style={{ paddingLeft: 34 }}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t("platform.marketplace.searchPlaceholder")}
            />
          </div>
          <select className="input" style={{ width: 200 }} value={role} onChange={(e) => setRole(e.target.value)}>
            {ROLES.map((r) => (
              <option key={r || "all"} value={r}>
                {r ? r.charAt(0).toUpperCase() + r.slice(1) : t("platform.marketplace.allRoles")}
              </option>
            ))}
          </select>
          <button type="submit" className="button secondary">{t("common.search")}</button>
        </form>
      </div>

      {!loaded ? (
        <TableSkeleton columns={3} />
      ) : !templates.length ? (
        <EmptyState icon={<Store size={20} strokeWidth={1.5} />} title={t("platform.marketplace.empty")} body="" />
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(310px, 1fr))", gap: 16 }}>
          {templates.map((tpl) => (
            <article key={tpl.id} className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 12 }}>
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 8 }}>
                  <span className="pill">
                    {tpl.is_builtin ? t("platform.marketplace.builtin") : tpl.is_public ? t("platform.marketplace.community") : t("platform.marketplace.privateTpl")}
                  </span>
                  {tpl.is_featured && (
                    <span className="pill" style={{ background: "var(--accent-soft, rgba(7,89,133,0.12))", color: "var(--accent, #075985)" }}>
                      <Sparkles size={11} style={{ marginRight: 4 }} /> {t("platform.marketplace.featured")}
                    </span>
                  )}
                </div>
                <h3 style={{ margin: "0 0 6px", fontSize: 16, fontWeight: 600 }}>{tpl.name}</h3>
                <p style={{ margin: "0 0 12px", fontSize: 13, color: "var(--muted)", lineHeight: 1.5 }}>{tpl.description}</p>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {tpl.role && <span className="pill">{tpl.role}</span>}
                  {tpl.tags.slice(0, 3).map((tag) => (
                    <span key={tag} className="pill">#{tag}</span>
                  ))}
                </div>
              </div>

              <div style={{ borderTop: "1px solid var(--border)", paddingTop: 12, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 12, color: "var(--muted)" }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                    <Users size={13} /> {t("platform.marketplace.uses", { count: tpl.use_count })}
                  </span>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 2 }}>
                    {[1, 2, 3, 4, 5].map((star) => (
                      <button
                        key={star}
                        type="button"
                        onClick={() => handleRate(tpl.id, star)}
                        title={`Rate ${star}/5`}
                        style={{ background: "none", border: "none", padding: 0, cursor: "pointer", color: (tpl.avg_rating || 0) >= star ? "#f59e0b" : "var(--muted)" }}
                      >
                        <Star size={12} fill={(tpl.avg_rating || 0) >= star ? "#f59e0b" : "none"} />
                      </button>
                    ))}
                    {tpl.avg_rating !== null && <span style={{ marginLeft: 3 }}>{tpl.avg_rating}</span>}
                  </span>
                </div>
                <button
                  type="button"
                  className="button primary"
                  onClick={() => {
                    setInstalling(tpl);
                    setAgentName(tpl.name);
                  }}
                >
                  {t("platform.marketplace.install")}
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      {installing && (
        <Modal open title={installing.name} onClose={() => setInstalling(null)}>
          <form onSubmit={handleInstall} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <label className="field">
              <span>{t("agents.list.thClient")}</span>
              <select className="input" value={clientId} onChange={(e) => setClientId(e.target.value)} required>
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>{t("agents.list.thAgent")}</span>
              <input className="input" value={agentName} onChange={(e) => setAgentName(e.target.value)} required />
            </label>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" className="button secondary" onClick={() => setInstalling(null)}>{t("common.cancel")}</button>
              <button type="submit" className="button primary" disabled={busy}>
                {busy ? t("platform.marketplace.installing") : t("platform.marketplace.install")}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {publishing && (
        <Modal open title={t("platform.marketplace.publishTitle")} onClose={() => setPublishing(false)}>
          <form onSubmit={handlePublish} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <label className="field">
              <span>{t("agents.list.thAgent")}</span>
              <select className="input" value={pubAgentId} onChange={(e) => setPubAgentId(e.target.value)}>
                {agents.map((a) => (
                  <option key={a.id} value={a.id}>{a.name}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Template Name</span>
              <input className="input" value={pubName} onChange={(e) => setPubName(e.target.value)} required />
            </label>
            <label className="field">
              <span>{t("platform.builder.descriptionLabel")}</span>
              <textarea className="input" rows={3} value={pubDesc} onChange={(e) => setPubDesc(e.target.value)} />
            </label>
            <label className="field">
              <span>{t("platform.builder.roleLabel")}</span>
              <select className="input" value={pubRole} onChange={(e) => setPubRole(e.target.value)}>
                {ROLES.filter(Boolean).map((r) => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
              <input type="checkbox" checked={pubPublic} onChange={(e) => setPubPublic(e.target.checked)} />
              <span>Share publicly with community</span>
            </label>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" className="button secondary" onClick={() => setPublishing(false)}>{t("common.cancel")}</button>
              <button type="submit" className="button primary" disabled={busy}>{t("platform.marketplace.publishBtn")}</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
