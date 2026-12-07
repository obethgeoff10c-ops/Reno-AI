"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import type { BolnaCall } from "@/types";

export function BolnaHistory({ agentId }: { agentId: string }) {
  const { t } = useLanguage();
  const [calls, setCalls] = useState<BolnaCall[]>([]);
  const [direction, setDirection] = useState<"" | "inbound" | "outbound">("");
  const [loading, setLoading] = useState(true);

  function load() {
    setLoading(true);
    const params = new URLSearchParams({ agent_id: agentId });
    if (direction) params.set("direction", direction);
    api<BolnaCall[]>(`/bolna/calls?${params.toString()}`)
      .then(setCalls)
      .catch(() => setCalls([]))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agentId, direction]);

  const completed = calls.filter((c) => c.status === "completed").length;
  const transferred = calls.filter((c) => c.transfer_occurred || c.status === "transferred").length;

  return (
    <div className="settings-form">
      <section className="panel">
        <div className="panel-head">
          <div>
            <h3>{t("phone.bolna.historyTitle")}</h3>
            <p>
              {t("phone.bolna.totalCalls")}: <strong>{calls.length}</strong> ·{" "}
              {t("phone.bolna.completedCalls")}: <strong>{completed}</strong> ·{" "}
              {t("phone.bolna.transferredCalls")}: <strong>{transferred}</strong>
            </p>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <select value={direction} onChange={(e) => setDirection(e.target.value as "" | "inbound" | "outbound")}>
              <option value="">{t("phone.bolna.filterAll")}</option>
              <option value="inbound">{t("phone.bolna.filterInbound")}</option>
              <option value="outbound">{t("phone.bolna.filterOutbound")}</option>
            </select>
            <button type="button" className="button secondary" onClick={load} disabled={loading}>
              <RefreshCw size={15} className={loading ? "spin" : ""} />
            </button>
          </div>
        </div>

        {!calls.length ? (
          <p className="field-help">{t("phone.bolna.noCalls")}</p>
        ) : (
          <div className="documents-list">
            {calls.map((c) => (
              <div key={c.id} className="document-row">
                <div>
                  <strong>
                    {c.caller_number || "Unknown"} {c.customer_name ? `· ${c.customer_name}` : ""}
                  </strong>
                  <small>
                    {c.direction.toUpperCase()} · Status: {c.status}
                    {c.duration_seconds != null ? ` · ${c.duration_seconds}s` : ""}
                    {c.transfer_occurred ? " · Transferred to human" : ""}
                    {c.call_reason ? ` · ${c.call_reason}` : ""}
                  </small>
                </div>
                <small>{new Date(c.started_at).toLocaleString()}</small>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
