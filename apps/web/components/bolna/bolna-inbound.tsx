"use client";

import { useState } from "react";
import { LoaderCircle, Save } from "lucide-react";
import { Alert } from "@/components/ui";
import { useToast } from "@/components/toast";
import { api, messageFrom } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import type { BolnaAgent } from "@/types";

export function BolnaInbound({
  agentId,
  config,
  onSaved,
}: {
  agentId: string;
  config: BolnaAgent | null;
  onSaved: (saved: BolnaAgent) => void;
}) {
  const { t } = useLanguage();
  const toast = useToast();

  const [inboundEnabled, setInboundEnabled] = useState(config?.inbound_enabled ?? false);
  const [phoneNumber, setPhoneNumber] = useState(config?.inbound_phone_number ?? "");
  const [timeoutSeconds, setTimeoutSeconds] = useState(config?.call_timeout_seconds ?? 300);
  const [busy, setBusy] = useState(false);

  if (!config) {
    return <Alert type="info">Save the Bolna Configuration tab first before configuring inbound calls.</Alert>;
  }

  async function save() {
    setBusy(true);
    try {
      const saved = await api<BolnaAgent>(`/bolna/agents/${agentId}`, {
        method: "PUT",
        body: JSON.stringify({
          inbound_enabled: inboundEnabled,
          inbound_phone_number: phoneNumber.trim() || null,
          call_timeout_seconds: timeoutSeconds,
        }),
      });
      onSaved(saved);
      toast.success(t("phone.bolna.configSaved"));
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  const webhookPath = typeof window !== "undefined" ? `${window.location.origin}/api/public/bolna/webhook` : "/api/public/bolna/webhook";

  return (
    <div className="settings-form">
      <section className="settings-section">
        <div className="settings-copy">
          <h3>{t("phone.bolna.inboundTitle")}</h3>
          <p>Assign your Plivo / Vobiz / Twilio number from Bolna and configure call timeout and webhook.</p>
        </div>
        <div className="settings-fields">
          <label className="switch-row">
            <span><strong>{t("phone.bolna.inboundEnabledLabel")}</strong></span>
            <input
              type="checkbox"
              checked={inboundEnabled}
              onChange={(e) => setInboundEnabled(e.target.checked)}
            />
          </label>
          <label>
            {t("phone.bolna.inboundNumberLabel")}
            <input
              value={phoneNumber}
              placeholder="+919876543210"
              onChange={(e) => setPhoneNumber(e.target.value)}
            />
          </label>
          <label>
            {t("phone.bolna.callTimeoutLabel")}
            <input
              type="number"
              min={30}
              max={3600}
              value={timeoutSeconds}
              onChange={(e) => setTimeoutSeconds(Number(e.target.value))}
            />
          </label>
          <label>
            Webhook URL (configure in Bolna dashboard)
            <input readOnly value={webhookPath} />
          </label>
        </div>
      </section>

      <div className="sticky-save">
        <div className="sticky-left" />
        <button type="button" className="button primary" disabled={busy} onClick={save}>
          {busy ? <LoaderCircle className="spin" size={17} /> : <Save size={17} />} {t("phone.bolna.saveConfig")}
        </button>
      </div>
    </div>
  );
}
