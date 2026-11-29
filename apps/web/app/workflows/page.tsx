"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Bot, Clock, Plus, Workflow } from "lucide-react";
import { api } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { EmptyState, PageHead, StatusBadge } from "@/components/ui";
import { TableSkeleton } from "@/components/skeleton";
import type { Agent, Client } from "@/types";

export default function WorkflowsPage() {
  const { t } = useLanguage();
  const [agents, setAgents] = useState<Agent[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    Promise.all([api<Agent[]>("/agents"), api<Client[]>("/clients")])
      .then(([a, c]) => {
        setAgents(a);
        setClients(c);
      })
      .catch(() => {})
      .finally(() => setLoaded(true));
  }, []);

  const scheduledCount = agents.filter((a) => a.schedule_enabled).length;
  const activeCount = agents.filter((a) => a.is_active).length;

  return (
    <div className="page">
      <PageHead
        eyebrow={t("workflows.eyebrow")}
        title={t("workflows.title")}
        description={t("workflows.description")}
        action={
          <Link href="/agents/new" className="button primary">
            <Plus size={16} strokeWidth={1.5} /> {t("agents.list.newAgent")}
          </Link>
        }
      />

      <section className="metrics-grid">
        <article className="metric-card">
          <div className="metric-card-head"><small>{t("workflows.metricActive")}</small><span className="live-dot" /></div>
          <strong>{loaded ? activeCount : "—"}</strong>
          <p>{t("workflows.metricActiveHint", { total: agents.length })}</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head"><small>{t("workflows.metricScheduled")}</small><span className="live-dot accent" /></div>
          <strong>{loaded ? scheduledCount : "—"}</strong>
          <p>{t("workflows.metricScheduledHint")}</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head"><small>{t("workflows.metricWorkspaces")}</small></div>
          <strong>{loaded ? clients.length : "—"}</strong>
          <p>{t("workflows.metricWorkspacesHint")}</p>
        </article>
        <article className="metric-card">
          <div className="metric-card-head"><small>{t("workflows.metricPortals")}</small></div>
          <strong>{loaded ? clients.filter((c) => c.portal_enabled).length : "—"}</strong>
          <p>{t("workflows.metricPortalsHint")}</p>
        </article>
      </section>

      {!loaded ? (
        <TableSkeleton columns={5} />
      ) : agents.length ? (
        <div className="table-shell">
          <table className="data-table">
            <thead>
              <tr>
                <th>{t("agents.list.thAgent")}</th>
                <th>{t("agents.list.thClient")}</th>
                <th>{t("workflows.colSchedule")}</th>
                <th>{t("agents.list.thStatus")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {agents.map((agent) => (
                <tr key={agent.id}>
                  <td>
                    <Link href={`/agents/${agent.id}`} className="entity-cell">
                      <span className="agent-avatar"><Bot size={16} strokeWidth={1.5} /></span>
                      <span>
                        <strong>{agent.name}</strong>
                        <small>{agent.model || t("agents.list.notConfigured")}</small>
                      </span>
                    </Link>
                  </td>
                  <td>
                    <Link href={`/clients/${agent.client_id}`} className="table-link">{agent.client.name}</Link>
                  </td>
                  <td>
                    <span className="pill">
                      <Clock size={12} strokeWidth={1.5} style={{ marginRight: 6 }} />
                      {agent.schedule_enabled ? t("workflows.scheduleActive") : t("workflows.scheduleAlways")}
                    </span>
                  </td>
                  <td><StatusBadge active={agent.is_active} /></td>
                  <td>
                    <Link href={`/agents/${agent.id}`} className="row-arrow" aria-label={agent.name}>
                      <ArrowRight size={16} strokeWidth={1.5} />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState
          icon={<Workflow size={20} strokeWidth={1.5} />}
          title={t("workflows.emptyTitle")}
          description={t("workflows.emptyDesc")}
          action={<Link href="/agents/new" className="button primary">{t("agents.list.newAgent")}</Link>}
        />
      )}
    </div>
  );
}
