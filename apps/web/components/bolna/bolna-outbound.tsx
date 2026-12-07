"use client";

import { FormEvent, useEffect, useState } from "react";
import { LoaderCircle, Pause, PhoneOutgoing, Play, UploadCloud } from "lucide-react";
import { Alert } from "@/components/ui";
import { useToast } from "@/components/toast";
import { api, apiUrl, messageFrom } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import type { BolnaAgent, BolnaCall, BolnaCampaign } from "@/types";

export function BolnaOutbound({
  agentId,
  config,
}: {
  agentId: string;
  config: BolnaAgent | null;
}) {
  const { t } = useLanguage();
  const toast = useToast();

  // Single call state
  const [customerNumber, setCustomerNumber] = useState("");
  const [fromNumber, setFromNumber] = useState(config?.inbound_phone_number ?? "");
  const [customerName, setCustomerName] = useState("");
  const [callReason, setCallReason] = useState("");
  const [calling, setCalling] = useState(false);

  // Campaign state
  const [campaigns, setCampaigns] = useState<BolnaCampaign[]>([]);
  const [campaignName, setCampaignName] = useState("");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [hoursStart, setHoursStart] = useState("09:00");
  const [hoursEnd, setHoursEnd] = useState("20:00");
  const [uploading, setUploading] = useState(false);

  function loadCampaigns() {
    api<BolnaCampaign[]>("/bolna/campaigns")
      .then((all) => setCampaigns(config ? all.filter((c) => c.bolna_agent_db_id === config.id) : all))
      .catch(() => {});
  }

  useEffect(() => {
    if (config) loadCampaigns();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config?.id]);

  if (!config) {
    return <Alert type="info">Save the Bolna Configuration tab first before placing outbound calls.</Alert>;
  }

  async function placeSingleCall(e: FormEvent) {
    e.preventDefault();
    if (!customerNumber.trim() || !fromNumber.trim()) return;
    setCalling(true);
    try {
      await api<BolnaCall>(`/bolna/agents/${agentId}/call`, {
        method: "POST",
        body: JSON.stringify({
          customer_number: customerNumber.trim(),
          from_number: fromNumber.trim(),
          customer_name: customerName.trim() || null,
          call_reason: callReason.trim() || null,
        }),
      });
      toast.success(t("phone.bolna.callInitiated"));
      setCustomerNumber("");
      setCustomerName("");
      setCallReason("");
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setCalling(false);
    }
  }

  async function launchCampaign(e: FormEvent) {
    e.preventDefault();
    if (!csvFile || !campaignName.trim()) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("name", campaignName.trim());
      if (fromNumber.trim()) form.append("from_phone_number", fromNumber.trim());
      if (hoursStart.trim()) form.append("calling_hours_start", hoursStart.trim());
      if (hoursEnd.trim()) form.append("calling_hours_end", hoursEnd.trim());
      form.append("csv_file", csvFile);

      const res = await fetch(apiUrl(`/bolna/agents/${agentId}/campaigns`), {
        method: "POST",
        credentials: "include",
        body: form,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "Campaign upload failed");
      }
      toast.success(t("phone.bolna.campaignCreated"));
      setCampaignName("");
      setCsvFile(null);
      loadCampaigns();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setUploading(false);
    }
  }

  async function toggleCampaign(c: BolnaCampaign) {
    const action = c.status === "paused" ? "resume" : "pause";
    try {
      await api(`/bolna/campaigns/${c.id}/${action}`, { method: "PUT" });
      loadCampaigns();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  }

  return (
    <div className="settings-form">
      {!config.bolna_agent_id && (
        <Alert type="error">
          This agent is not synced with Bolna yet{config.last_error ? `: ${config.last_error}` : ". Clicking Start call will attempt to auto-sync it with Bolna (make sure your Bolna API key is saved in Settings › Phone calls)."}
        </Alert>
      )}
      <form className="settings-section" onSubmit={placeSingleCall}>
        <div className="settings-copy">
          <h3>{t("phone.bolna.outboundSingleTitle")}</h3>
          <p>Initiate a single outbound call. Requires explicit confirmation via the Start call button.</p>
        </div>
        <div className="settings-fields">
          <div className="wa-agent-row">
            <label>
              {t("phone.bolna.customerNumberLabel")}
              <input
                required
                value={customerNumber}
                placeholder="+919876543210"
                onChange={(e) => setCustomerNumber(e.target.value)}
              />
            </label>
            <label>
              {t("phone.bolna.fromNumberLabel")}
              <input
                required
                value={fromNumber}
                placeholder="+919800000000"
                onChange={(e) => setFromNumber(e.target.value)}
              />
            </label>
          </div>
          <div className="wa-agent-row">
            <label>
              {t("phone.bolna.customerNameLabel")}
              <input value={customerName} placeholder="Karthik" onChange={(e) => setCustomerName(e.target.value)} />
            </label>
            <label>
              {t("phone.bolna.callReasonLabel")}
              <input value={callReason} placeholder="Order confirmation / Callback" onChange={(e) => setCallReason(e.target.value)} />
            </label>
          </div>
          <div>
            <button type="submit" className="button primary" disabled={calling}>
              {calling ? <LoaderCircle className="spin" size={16} /> : <PhoneOutgoing size={16} />} {t("phone.bolna.startCall")}
            </button>
          </div>
        </div>
      </form>

      <form className="settings-section" onSubmit={launchCampaign}>
        <div className="settings-copy">
          <h3>{t("phone.bolna.campaignsTitle")}</h3>
          <p>Upload a CSV with <code>contact_number</code>, <code>customer_name</code>, and <code>call_reason</code>. Duplicate numbers are skipped automatically.</p>
        </div>
        <div className="settings-fields">
          <label>
            {t("phone.bolna.campaignNameLabel")}
            <input required value={campaignName} placeholder="COD Confirmation Batch" onChange={(e) => setCampaignName(e.target.value)} />
          </label>
          <div className="wa-agent-row">
            <label>
              {t("phone.bolna.callingHoursStart")}
              <input value={hoursStart} placeholder="09:00" onChange={(e) => setHoursStart(e.target.value)} />
            </label>
            <label>
              {t("phone.bolna.callingHoursEnd")}
              <input value={hoursEnd} placeholder="20:00" onChange={(e) => setHoursEnd(e.target.value)} />
            </label>
          </div>
          <label>
            {t("phone.bolna.campaignCsvLabel")}
            <input type="file" accept=".csv,text/csv" required onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)} />
          </label>
          <div>
            <button type="submit" className="button secondary" disabled={uploading || !csvFile}>
              {uploading ? <LoaderCircle className="spin" size={16} /> : <UploadCloud size={16} />} {t("phone.bolna.launchCampaign")}
            </button>
          </div>

          {campaigns.length > 0 && (
            <div className="documents-list" style={{ marginTop: 12 }}>
              {campaigns.map((c) => (
                <div key={c.id} className="document-row">
                  <div>
                    <strong>{c.name}</strong>
                    <small>
                      Status: {c.status} · Total: {c.total_calls} · Success: {c.success_count} · Failed: {c.fail_count}
                    </small>
                  </div>
                  {(c.status === "pending" || c.status === "running" || c.status === "paused") && (
                    <button type="button" className="button ghost" onClick={() => toggleCampaign(c)}>
                      {c.status === "paused" ? <><Play size={14} /> {t("phone.bolna.resumeCampaign")}</> : <><Pause size={14} /> {t("phone.bolna.pauseCampaign")}</>}
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </form>
    </div>
  );
}
