"use client";

import { useEffect, useState } from "react";
import { AudioLines, LoaderCircle, Mic, PhoneCall, Save } from "lucide-react";
import { VoicePicker } from "@/components/voice-picker";
import { BolnaAgentConfig } from "@/components/bolna/bolna-agent-config";
import { BolnaInbound } from "@/components/bolna/bolna-inbound";
import { BolnaOutbound } from "@/components/bolna/bolna-outbound";
import { BolnaHistory } from "@/components/bolna/bolna-history";
import { useToast } from "@/components/toast";
import { api, messageFrom } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import type { Agent, BolnaAgent } from "@/types";

type BolnaSubTab = "config" | "inbound" | "outbound" | "history";

/** A voice agent's Voice tab: supports both ElevenLabs (existing) and Bolna AI
 * (Tanglish / Tamil / English via Sarvam STT/TTS + OpenAI). */
export function AgentVoiceTab({ agent, onSaved }: { agent: Agent; onSaved: (agent: Agent) => void }) {
  const { t, lang } = useLanguage();
  const toast = useToast();

  const [voiceProvider, setVoiceProvider] = useState<"elevenlabs" | "bolna">(agent.voice_provider || "elevenlabs");
  const [voice, setVoice] = useState({ id: agent.voice_id, name: agent.voice_name });
  const [greeting, setGreeting] = useState(agent.greeting);
  const [busy, setBusy] = useState(false);

  // Bolna state
  const [bolnaConfig, setBolnaConfig] = useState<BolnaAgent | null>(null);
  const [bolnaLoaded, setBolnaLoaded] = useState(false);
  const [bolnaTab, setBolnaTab] = useState<BolnaSubTab>("config");

  useEffect(() => {
    if (voiceProvider === "bolna") {
      setBolnaLoaded(false);
      api<BolnaAgent>(`/bolna/agents/${agent.id}`)
        .then(setBolnaConfig)
        .catch(() => setBolnaConfig(null))
        .finally(() => setBolnaLoaded(true));
    }
  }, [agent.id, voiceProvider]);

  const changed = voice.id !== agent.voice_id || greeting.trim() !== agent.greeting || voiceProvider !== (agent.voice_provider || "elevenlabs");

  async function saveElevenlabs() {
    setBusy(true);
    try {
      const saved = await api<Agent>(`/agents/${agent.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          voice_provider: "elevenlabs",
          voice_id: voice.id,
          voice_name: voice.name,
          greeting: greeting.trim(),
        }),
      });
      onSaved(saved);
      toast.success(t("phone.agent.saved"));
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function switchProvider(next: "elevenlabs" | "bolna") {
    setVoiceProvider(next);
    if (next !== (agent.voice_provider || "elevenlabs")) {
      try {
        const saved = await api<Agent>(`/agents/${agent.id}`, {
          method: "PATCH",
          body: JSON.stringify({ voice_provider: next }),
        });
        onSaved(saved);
      } catch (err) {
        toast.error(messageFrom(err));
      }
    }
  }

  return (
    <div className="settings-form">
      <div className="panel glass" style={{ padding: "20px 24px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 20, flexWrap: "wrap", marginBottom: 20 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
          <div className={`voice-orb${agent.is_active ? " calling" : ""}`}>
            <Mic size={28} color="#fff" strokeWidth={1.75} />
          </div>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <strong style={{ fontSize: 16 }}>{agent.name}</strong>
              <span className="kind-badge">{voiceProvider === "bolna" ? "Bolna AI" : "ElevenLabs"}</span>
            </div>
            <p style={{ margin: 0, fontSize: 13, color: "var(--muted)" }}>
              {voiceProvider === "bolna"
                ? (bolnaConfig?.bolna_agent_id ? `Synced · ${bolnaConfig.language || "Tanglish"}` : "Ready to sync with Bolna AI")
                : (voice.name ? `Voice: ${voice.name}` : "Select a voice below")}
            </p>
          </div>
        </div>
        <div className={`voice-waveform${agent.is_active ? " active" : ""}`} aria-hidden="true">
          <span className="bar" style={{ height: 10 }} />
          <span className="bar" style={{ height: 18 }} />
          <span className="bar" style={{ height: 24 }} />
          <span className="bar" style={{ height: 14 }} />
          <span className="bar" style={{ height: 22 }} />
          <span className="bar" style={{ height: 12 }} />
          <span className="bar" style={{ height: 16 }} />
        </div>
      </div>

      <section className="settings-section">
        <div className="settings-copy">
          <h3>{t("phone.bolna.providerLabel")}</h3>
          <p>Choose which voice platform powers this agent&apos;s phone calls.</p>
        </div>
        <div className="settings-fields">
          <div className="provider-card-grid">
            <button
              type="button"
              className={`provider-card${voiceProvider === "elevenlabs" ? " selected" : ""}`}
              onClick={() => switchProvider("elevenlabs")}
            >
              <span className="provider-card-icon"><AudioLines size={18} strokeWidth={1.5} /></span>
              <strong>{t("phone.bolna.providerElevenlabs")}</strong>
              <p>Neural voice synthesis with low-latency conversational audio.</p>
            </button>
            <button
              type="button"
              className={`provider-card${voiceProvider === "bolna" ? " selected" : ""}`}
              onClick={() => switchProvider("bolna")}
            >
              <span className="provider-card-icon"><PhoneCall size={18} strokeWidth={1.5} /></span>
              <strong>{t("phone.bolna.providerBolna")}</strong>
              <p>Sarvam Tanglish / Tamil / English STT &amp; TTS with Vobiz telephony.</p>
            </button>
          </div>
        </div>
      </section>

      {voiceProvider === "elevenlabs" && (
        <>
          <section className="settings-section">
            <div className="settings-copy">
              <h3>{t("phone.agent.voiceTitle")}</h3>
              <p>{t("phone.agent.voiceCopy")}</p>
            </div>
            <div className="settings-fields">
              <VoicePicker language={agent.prompt_language || lang} value={voice.id} name={voice.name} onChange={setVoice} />
              <label>
                {t("phone.channel.greetingLabel")}
                <textarea rows={2} maxLength={600} value={greeting} placeholder={t("phone.channel.greetingPlaceholder")} onChange={(e) => setGreeting(e.target.value)} />
              </label>
              <span className="field-help">{t("phone.channel.greetingHint")}</span>
            </div>
          </section>
          <div className="sticky-save">
            <div className="sticky-left" />
            <button type="button" className="button primary" disabled={busy || !changed} onClick={saveElevenlabs}>
              {busy ? <LoaderCircle className="spin" size={17} /> : <Save size={17} />} {t("phone.agent.save")}
            </button>
          </div>
        </>
      )}

      {voiceProvider === "bolna" && (
        <>
          <div className="section-tabs" style={{ display: "flex", gap: 8, marginBottom: 16 }}>
            {(
              [
                ["config", t("phone.bolna.tabConfig")],
                ["inbound", t("phone.bolna.tabInbound")],
                ["outbound", t("phone.bolna.tabOutbound")],
                ["history", t("phone.bolna.tabHistory")],
              ] as [BolnaSubTab, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`button ${bolnaTab === key ? "primary" : "secondary"}`}
                onClick={() => setBolnaTab(key)}
              >
                {label}
              </button>
            ))}
          </div>

          {!bolnaLoaded ? (
            <LoaderCircle className="spin" size={20} />
          ) : (
            <>
              {bolnaTab === "config" && (
                <BolnaAgentConfig
                  agentId={agent.id}
                  agentName={agent.name}
                  config={bolnaConfig}
                  onSaved={(saved) => setBolnaConfig(saved)}
                />
              )}
              {bolnaTab === "inbound" && (
                <BolnaInbound
                  agentId={agent.id}
                  config={bolnaConfig}
                  onSaved={(saved) => setBolnaConfig(saved)}
                />
              )}
              {bolnaTab === "outbound" && (
                <BolnaOutbound agentId={agent.id} config={bolnaConfig} />
              )}
              {bolnaTab === "history" && <BolnaHistory agentId={agent.id} />}
            </>
          )}
        </>
      )}
    </div>
  );
}
