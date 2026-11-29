"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Building2, CheckCircle2, Cpu, KeyRound, Settings } from "lucide-react";
import { api } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { PROVIDERS } from "@/lib/providers";
import { PageHead, StatusBadge } from "@/components/ui";
import { TableSkeleton } from "@/components/skeleton";
import type { Client, Provider } from "@/types";

export default function IntegrationsPage() {
  const { t } = useLanguage();
  const [providers, setProviders] = useState<Provider[]>([]);
  const [clients, setClients] = useState<Client[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    Promise.all([api<Provider[]>("/providers"), api<Client[]>("/clients")])
      .then(([p, c]) => {
        setProviders(p);
        setClients(c);
      })
      .catch(() => {})
      .finally(() => setLoaded(true));
  }, []);

  return (
    <div className="page">
      <PageHead
        eyebrow={t("integrations.eyebrow")}
        title={t("integrations.title")}
        description={t("integrations.description")}
        action={
          <Link href="/settings" className="button secondary">
            <Settings size={16} strokeWidth={1.5} /> {t("integrations.manageKeys")}
          </Link>
        }
      />

      <section className="section-block" style={{ marginTop: 0 }}>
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
                    <span className={configured ? "pill green" : "pill"}>
                      {configured ? t("integrations.connected") : t("integrations.notConfigured")}
                    </span>
                  </div>
                  <p>{state?.api_key_masked || t("integrations.keyHint")}</p>
                </div>
                <div className="connection-actions">
                  <Link href="/settings" className="button secondary small">
                    <KeyRound size={14} strokeWidth={1.5} /> {t("common.configure")}
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      <section className="section-block">
        <div className="section-heading">
          <div>
            <h2>{t("integrations.channelsHeading")}</h2>
            <p>{t("integrations.channelsCopy")}</p>
          </div>
        </div>
        {!loaded ? (
          <TableSkeleton columns={4} rows={4} />
        ) : (
          <div className="table-shell">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{t("clients.list.colClient")}</th>
                  <th>{t("clients.list.colPortal")}</th>
                  <th>{t("clients.list.colStatus")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {clients.map((client) => (
                  <tr key={client.id}>
                    <td>
                      <Link href={`/clients/${client.id}/channels`} className="entity-cell">
                        <span className="entity-avatar"><Building2 size={16} strokeWidth={1.5} /></span>
                        <span>
                          <strong>{client.name}</strong>
                          <small>{t("integrations.manageChannels")}</small>
                        </span>
                      </Link>
                    </td>
                    <td>
                      <span className={client.portal_enabled ? "pill green" : "pill"}>
                        {client.portal_enabled ? <><CheckCircle2 size={12} strokeWidth={1.5} style={{ marginRight: 4 }} /> {t("clients.list.portalPublished")}</> : t("clients.list.portalUnpublished")}
                      </span>
                    </td>
                    <td><StatusBadge active={client.is_active} /></td>
                    <td>
                      <Link href={`/clients/${client.id}/channels`} className="row-arrow" aria-label={client.name}>
                        <ArrowRight size={16} strokeWidth={1.5} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
