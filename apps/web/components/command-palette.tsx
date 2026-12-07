"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Bot, Building2, Search, Workflow, X } from "lucide-react";
import { api } from "@/lib/api";
import { useT } from "@/lib/i18n";
import type { Agent, Client } from "@/types";

type Item = { id: string; label: string; sub?: string; href: string; kind: "nav" | "agent" | "client" };

export function CommandPalette() {
  const router = useRouter();
  const t = useT();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [agents, setAgents] = useState<Agent[]>([]);
  const [clients, setClients] = useState<Client[]>([]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    Promise.all([api<Agent[]>("/agents").catch(() => []), api<Client[]>("/clients").catch(() => [])]).then(([a, c]) => {
      setAgents(a);
      setClients(c);
    });
  }, [open]);

  const items = useMemo<Item[]>(() => {
    const navItems: Item[] = [
      { id: "nav-home", label: t("nav.home"), href: "/", kind: "nav" },
      { id: "nav-agents", label: t("nav.agents"), href: "/agents", kind: "nav" },
      { id: "nav-new", label: t("nav.builder"), href: "/agents/new", kind: "nav" },
      { id: "nav-studio", label: t("nav.studio"), href: "/studio", kind: "nav" },
      { id: "nav-workflows", label: t("nav.workflows"), href: "/workflows", kind: "nav" },
      { id: "nav-intelligence", label: t("nav.intelligence"), href: "/intelligence", kind: "nav" },
      { id: "nav-trust", label: t("nav.trust"), href: "/trust", kind: "nav" },
      { id: "nav-integrations", label: t("nav.integrations"), href: "/integrations", kind: "nav" },
      { id: "nav-inbox", label: t("nav.inbox"), href: "/inbox", kind: "nav" },
      { id: "nav-reports", label: t("nav.reports"), href: "/reports", kind: "nav" },
      { id: "nav-clients", label: t("nav.clients"), href: "/clients", kind: "nav" },
      { id: "nav-settings", label: t("nav.settings"), href: "/settings", kind: "nav" },
    ];
    const agentItems: Item[] = agents.map((a) => ({
      id: `agent-${a.id}`,
      label: a.name,
      sub: a.client?.name || a.model,
      href: `/agents/${a.id}`,
      kind: "agent",
    }));
    const clientItems: Item[] = clients.map((c) => ({
      id: `client-${c.id}`,
      label: c.name,
      sub: c.portal_slug || undefined,
      href: `/clients/${c.id}`,
      kind: "client",
    }));
    const all = [...navItems, ...agentItems, ...clientItems];
    const q = query.trim().toLowerCase();
    if (!q) return all.slice(0, 14);
    return all.filter((i) => i.label.toLowerCase().includes(q) || (i.sub || "").toLowerCase().includes(q)).slice(0, 14);
  }, [agents, clients, query, t]);

  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={() => setOpen(false)} role="dialog" aria-modal="true" aria-label="Command palette">
      <div className="modal-card" style={{ maxWidth: 520, padding: 0, overflow: "hidden" }} onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "12px 14px", borderBottom: "1px solid var(--border, rgba(0,0,0,0.08))" }}>
          <Search size={16} />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to page, agent, or client… (Esc)"
            style={{ flex: 1, border: "none", outline: "none", background: "transparent" }}
          />
          <button type="button" className="icon-button" onClick={() => setOpen(false)} aria-label="Close"><X size={15} /></button>
        </div>
        <div style={{ maxHeight: 340, overflowY: "auto", padding: 8, display: "grid", gap: 4 }}>
          {items.map((item) => (
            <button
              key={item.id}
              type="button"
              className="button ghost"
              style={{ justifyContent: "space-between", width: "100%", textAlign: "left" }}
              onClick={() => {
                setOpen(false);
                router.push(item.href);
              }}
            >
              <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                {item.kind === "agent" ? <Bot size={14} /> : item.kind === "client" ? <Building2 size={14} /> : <Workflow size={14} />}
                <strong>{item.label}</strong>
              </span>
              {item.sub && <small style={{ opacity: 0.65 }}>{item.sub}</small>}
            </button>
          ))}
          {!items.length && <small style={{ padding: 12, opacity: 0.7 }}>No matches</small>}
        </div>
      </div>
    </div>
  );
}
