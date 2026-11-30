"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { NewAgentMenu } from "@/components/new-agent-menu";
import { DEFAULT_PAGE_SIZE, pageSlice, TablePager } from "@/components/table-pager";
import { ArrowRight, Bot, Copy, Download, Phone, Search, Upload } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { agentsListExtensions } from "@/lib/extensions/agents-list";
import { useLanguage } from "@/lib/i18n";
import { businessLabel, useIndustries } from "@/lib/industries";
import { EmptyState, Modal, PageHead, StatusBadge } from "@/components/ui";
import { TableSkeleton } from "@/components/skeleton";
import { useToast } from "@/components/toast";
import { modelLabel } from "@/lib/providers";
import type { Agent, Client } from "@/types";

export default function AgentsPage() {
  const { t, lang } = useLanguage();
  const router = useRouter();
  const toast = useToast();
  const catalog = useIndustries();
  const [agents, setAgents] = useState<Agent[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [clientId, setClientId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [importClientId, setImportClientId] = useState("");
  const [importJson, setImportJson] = useState("");
  const [busy, setBusy] = useState(false);
  const scope = agentsListExtensions.useScope();

  const reload = () =>
    Promise.all([api<Agent[]>("/agents"), api<Client[]>("/clients")]).then(([a, c]) => {
      setAgents(a);
      setClients(c);
      if (c.length && !importClientId) setImportClientId(c[0].id);
    });

  useEffect(() => {
    reload().catch(() => {}).finally(() => setLoaded(true));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const visible = useMemo(
    () =>
      agents.filter(
        (agent) =>
          (clientId ? agent.client_id === clientId : !scope.hiddenClientIds.includes(agent.client_id)) &&
          (!statusFilter || (agent.status || (agent.is_active ? "published" : "paused")) === statusFilter) &&
          `${agent.name} ${agent.role || ""} ${agent.client.name}`.toLowerCase().includes(search.toLowerCase()),
      ),
    [agents, clientId, statusFilter, search, scope.hiddenClientIds],
  );

  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  useEffect(() => {
    setPage(0);
  }, [clientId, statusFilter, search, pageSize, scope.hiddenClientIds]);
  const rows = pageSlice(visible, page, pageSize);

  const cloneAgent = async (agent: Agent) => {
    try {
      const cloned = await api<Agent>(`/agents/${agent.id}/clone`, { method: "POST", body: JSON.stringify({}) });
      toast.success(`Cloned "${agent.name}"`);
      router.push(`/agents/${cloned.id}`);
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  const exportAgent = async (agent: Agent) => {
    try {
      const bundle = await api<Record<string, unknown>>(`/agents/${agent.id}/export`);
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${agent.name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.reno-agent.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  const handleImport = async (e: FormEvent) => {
    e.preventDefault();
    if (!importClientId || !importJson.trim()) return;
    setBusy(true);
    try {
      const bundle = JSON.parse(importJson);
      const created = await api<Agent>("/agents/import", {
        method: "POST",
        body: JSON.stringify({ client_id: importClientId, bundle }),
      });
      toast.success(`Imported "${created.name}"`);
      setImportOpen(false);
      setImportJson("");
      router.push(`/agents/${created.id}`);
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <PageHead
        eyebrow={t("agents.list.eyebrow")}
        title={t("agents.list.title")}
        description={t("agents.list.description")}
        action={
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button type="button" className="button secondary" onClick={() => setImportOpen(true)} disabled={!clients.length}>
              <Upload size={15} /> {t("platform.builder.importJson")}
            </button>
            <NewAgentMenu label={t("agents.list.newAgent")} />
          </div>
        }
      />
      <div className="toolbar filters">
        <label className="search-box">
          <Search size={18} />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t("agents.list.searchPlaceholder")} />
        </label>
        <label className="filter-select">
          {t("agents.list.clientLabel")}
          <select value={clientId} onChange={(e) => setClientId(e.target.value)}>
            <option value="">{t("agents.list.allClients")}</option>
            {clients.map((client) => (
              <option value={client.id} key={client.id}>
                {client.name}
              </option>
            ))}
          </select>
        </label>
        <label className="filter-select">
          {t("agents.list.thStatus")}
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All</option>
            <option value="published">Published</option>
            <option value="testing">Testing</option>
            <option value="draft">Draft</option>
            <option value="paused">Paused</option>
            <option value="archived">Archived</option>
          </select>
        </label>
        {scope.control}
      </div>
      {!loaded || !scope.ready ? (
        <TableSkeleton columns={5} />
      ) : visible.length ? (
        <div className="table-shell">
          <table className="data-table">
            <thead>
              <tr>
                <th>{t("agents.list.thAgent")}</th>
                <th>{t("agents.list.thClient")}</th>
                <th>{t("agents.list.thModel")}</th>
                <th>{t("agents.list.thStatus")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((agent) => (
                <tr key={agent.id}>
                  <td>
                    <Link href={`/agents/${agent.id}`} className="entity-cell">
                      <span className="agent-avatar">{agent.kind === "voice" ? <Phone size={18} /> : <Bot size={18} />}</span>
                      <span>
                        <strong>
                          {agent.name}
                          {agent.kind === "voice" && (
                            <>
                              {" "}
                              <em className="kind-badge">{t("phone.agent.badge")}</em>
                            </>
                          )}
                          {agent.role && (
                            <>
                              {" "}
                              <em className="kind-badge">{agent.role}</em>
                            </>
                          )}
                        </strong>
                        <small>{businessLabel(catalog, agent.client, lang)}</small>
                      </span>
                    </Link>
                  </td>
                  <td>
                    <Link href={`/clients/${agent.client_id}`} className="table-link">
                      {agent.client.name}
                    </Link>
                  </td>
                  <td>
                    {agent.model ? (
                      <span className="entity-cell">
                        <strong>{modelLabel(agent.model)}</strong>
                        <small>{agent.model}</small>
                      </span>
                    ) : (
                      <span className="muted">{t("agents.list.notConfigured")}</span>
                    )}
                  </td>
                  <td>
                    <StatusBadge active={agent.is_active} />
                    {agent.status && agent.status !== "published" && (
                      <span className="pill" style={{ marginLeft: 6 }}>
                        {agent.status}
                      </span>
                    )}
                  </td>
                  <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                    <button type="button" className="icon-button" title={t("platform.builder.clone")} onClick={() => cloneAgent(agent)}>
                      <Copy size={15} />
                    </button>
                    <button type="button" className="icon-button" title={t("platform.builder.exportJson")} onClick={() => exportAgent(agent)}>
                      <Download size={15} />
                    </button>
                    <Link href={`/agents/${agent.id}`} className="row-arrow">
                      <ArrowRight size={17} />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <TablePager
            label={t("agents.list.count", { count: visible.length })}
            total={visible.length}
            page={page}
            pageSize={pageSize}
            onPage={setPage}
            onPageSize={setPageSize}
          />
        </div>
      ) : (
        <EmptyState
          icon={<Bot />}
          title={t("agents.list.emptyTitle")}
          description={clients.length ? t("agents.list.emptyWithClients") : t("agents.list.emptyNoClients")}
          action={
            <Link href={clients.length ? "/agents/new" : "/clients/new"} className="button primary">
              {t("agents.list.continue")}
            </Link>
          }
        />
      )}

      {importOpen && (
        <Modal open title={t("platform.builder.importJson")} onClose={() => setImportOpen(false)}>
          <form onSubmit={handleImport} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <label className="field">
              <span>{t("agents.list.thClient")}</span>
              <select className="input" value={importClientId} onChange={(e) => setImportClientId(e.target.value)} required>
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Agent JSON Bundle</span>
              <textarea
                className="input"
                rows={8}
                value={importJson}
                onChange={(e) => setImportJson(e.target.value)}
                placeholder='{"format": "reno-agent-v1", "agent": {"name": "..."}}'
                required
              />
            </label>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" className="button secondary" onClick={() => setImportOpen(false)}>
                {t("common.cancel")}
              </button>
              <button type="submit" className="button primary" disabled={busy}>
                {busy ? t("common.loading") : t("platform.builder.importJson")}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
