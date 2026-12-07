"use client";

import { useState } from "react";
import { LoaderCircle, RefreshCw, Save, Sparkles } from "lucide-react";
import { Alert } from "@/components/ui";
import { useToast } from "@/components/toast";
import { api, messageFrom } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import type { BolnaAgent, BolnaLanguage } from "@/types";

const TANGLISH_DEFAULTS = {
  language: "tanglish" as BolnaLanguage,
  telephony_provider: "vobiz" as const,
  stt_provider: "sarvam",
  stt_model: "saaras:v4",
  tts_provider: "sarvam",
  tts_model: "bulbul:v3",
  llm_provider: "openai",
  llm_model: "gpt-4.1-mini",
  temperature: 0.3,
  max_tokens: 400,
  welcome_message: "Vanakkam! Customer support-ku welcome. Naan ungalukku eppadi help pannalam?",
  transfer_message: "Oru nimisham, ungala namma team kitta connect panren.",
};

export function BolnaAgentConfig({
  agentId,
  agentName,
  config,
  onSaved,
}: {
  agentId: string;
  agentName: string;
  config: BolnaAgent | null;
  onSaved: (saved: BolnaAgent) => void;
}) {
  const { t } = useLanguage();
  const toast = useToast();

  const [name, setName] = useState(config?.name ?? agentName);
  const [bolnaAgentId, setBolnaAgentId] = useState(config?.bolna_agent_id ?? "");
  const [language, setLanguage] = useState<BolnaLanguage>(config?.language ?? "tanglish");
  const [telephonyProvider, setTelephonyProvider] = useState<"vobiz" | "plivo" | "twilio">(
    config?.telephony_provider ?? "vobiz"
  );
  const [sttProvider, setSttProvider] = useState(config?.stt_provider ?? "sarvam");
  const [sttModel, setSttModel] = useState(config?.stt_model ?? "saaras:v4");
  const [ttsProvider, setTtsProvider] = useState(config?.tts_provider ?? "sarvam");
  const [ttsModel, setTtsModel] = useState(config?.tts_model ?? "bulbul:v3");
  const [ttsVoice, setTtsVoice] = useState(config?.tts_voice ?? "");
  const [llmProvider, setLlmProvider] = useState(config?.llm_provider ?? "openai");
  const [llmModel, setLlmModel] = useState(config?.llm_model ?? "gpt-4.1-mini");
  const [temperature, setTemperature] = useState(config?.temperature ?? 0.3);
  const [maxTokens, setMaxTokens] = useState(config?.max_tokens ?? 400);
  const [welcomeMessage, setWelcomeMessage] = useState(config?.welcome_message ?? TANGLISH_DEFAULTS.welcome_message);
  const [transferNumber, setTransferNumber] = useState(config?.transfer_number ?? "");
  const [transferMessage, setTransferMessage] = useState(config?.transfer_message ?? TANGLISH_DEFAULTS.transfer_message);
  const [busy, setBusy] = useState(false);
  const [syncing, setSyncing] = useState(false);

  function applyLanguagePreset(lang: BolnaLanguage) {
    setLanguage(lang);
    if (lang === "tanglish" || lang === "ta") {
      setTelephonyProvider("vobiz");
      setSttProvider("sarvam");
      setSttModel("saaras:v4");
      setTtsProvider("sarvam");
      setTtsModel("bulbul:v3");
      setLlmProvider("openai");
      setLlmModel("gpt-4.1-mini");
      setTemperature(0.3);
      setMaxTokens(400);
    } else {
      setTelephonyProvider("twilio");
      setSttProvider("deepgram");
      setSttModel("nova-2");
      setTtsProvider("elevenlabs");
      setTtsModel("");
      setLlmProvider("openai");
      setLlmModel("gpt-4.1-mini");
    }
  }

  async function save() {
    setBusy(true);
    try {
      const payload = {
        name: name.trim() || agentName,
        bolna_agent_id: bolnaAgentId.trim() || null,
        language,
        telephony_provider: telephonyProvider,
        stt_provider: sttProvider.trim(),
        stt_model: sttModel.trim(),
        tts_provider: ttsProvider.trim(),
        tts_model: ttsModel.trim(),
        tts_voice: ttsVoice.trim(),
        llm_provider: llmProvider.trim(),
        llm_model: llmModel.trim(),
        temperature,
        max_tokens: maxTokens,
        welcome_message: welcomeMessage.trim(),
        transfer_number: transferNumber.trim() || null,
        transfer_message: transferMessage.trim(),
      };
      const saved = await api<BolnaAgent>(`/bolna/agents/${agentId}`, {
        method: config ? "PUT" : "POST",
        body: JSON.stringify(payload),
      });
      onSaved(saved);
      if (saved.bolna_agent_id) setBolnaAgentId(saved.bolna_agent_id);
      if (saved.last_error) {
        toast.error(`Saved locally, but Bolna sync failed: ${saved.last_error}`);
      } else {
        toast.success(t("phone.bolna.configSaved"));
      }
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function syncNow() {
    setSyncing(true);
    try {
      const saved = await api<BolnaAgent>(`/bolna/agents/${agentId}/sync`, { method: "POST" });
      onSaved(saved);
      if (saved.bolna_agent_id) setBolnaAgentId(saved.bolna_agent_id);
      toast.success("Synced with Bolna AI.");
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setSyncing(false);
    }
  }

  return (
    <div className="settings-form">
      {config?.last_error && <Alert type="error">{config.last_error}</Alert>}

      <section className="settings-section">
        <div className="settings-copy">
          <h3>{t("phone.bolna.title")}</h3>
          <p>{t("phone.bolna.subtitle")}</p>
          <button
            type="button"
            className="button secondary"
            style={{ marginTop: 10 }}
            onClick={() => applyLanguagePreset("tanglish")}
          >
            <Sparkles size={15} /> Apply Tanglish + Sarvam Defaults
          </button>
        </div>
        <div className="settings-fields">
          <label>
            Agent name
            <input value={name} maxLength={180} onChange={(e) => setName(e.target.value)} />
          </label>
          <div className="wa-agent-row">
            <label>
              {t("phone.bolna.languageLabel")}
              <select value={language} onChange={(e) => applyLanguagePreset(e.target.value as BolnaLanguage)}>
                <option value="tanglish">{t("phone.bolna.langTanglish")}</option>
                <option value="ta">{t("phone.bolna.langTamil")}</option>
                <option value="en">{t("phone.bolna.langEnglish")}</option>
              </select>
            </label>
            <label>
              Telephony Provider (in Bolna)
              <select
                value={telephonyProvider}
                onChange={(e) => setTelephonyProvider(e.target.value as "vobiz" | "plivo" | "twilio")}
              >
                <option value="vobiz">Vobiz (India +91)</option>
                <option value="plivo">Plivo (India +91)</option>
                <option value="twilio">Twilio (Global / US)</option>
              </select>
            </label>
          </div>
          <label>
            Bolna Agent ID (optional — leave blank to auto-create)
            <input
              value={bolnaAgentId}
              placeholder="Auto-generated on save, or paste existing ID from platform.bolna.ai"
              onChange={(e) => setBolnaAgentId(e.target.value)}
            />
          </label>
          <label>
            {t("phone.bolna.welcomeLabel")}
            <textarea
              rows={2}
              maxLength={1000}
              value={welcomeMessage}
              placeholder={t("phone.bolna.welcomePlaceholder")}
              onChange={(e) => setWelcomeMessage(e.target.value)}
            />
          </label>
        </div>
      </section>

      <section className="settings-section">
        <div className="settings-copy">
          <h3>Voice &amp; Intelligence</h3>
          <p>Configure STT (Sarvam Saaras v4), TTS (Sarvam Bulbul v3), and LLM settings.</p>
        </div>
        <div className="settings-fields">
          <div className="wa-agent-row">
            <label>
              STT Provider
              <input value={sttProvider} onChange={(e) => setSttProvider(e.target.value)} />
            </label>
            <label>
              STT Model
              <input value={sttModel} onChange={(e) => setSttModel(e.target.value)} />
            </label>
          </div>
          <div className="wa-agent-row">
            <label>
              TTS Provider
              <input value={ttsProvider} onChange={(e) => setTtsProvider(e.target.value)} />
            </label>
            <label>
              TTS Model
              <input value={ttsModel} onChange={(e) => setTtsModel(e.target.value)} />
            </label>
          </div>
          <label>
            TTS Voice (optional)
            <input value={ttsVoice} placeholder="e.g. meera / pavithra" onChange={(e) => setTtsVoice(e.target.value)} />
          </label>
          <div className="wa-agent-row">
            <label>
              LLM Provider
              <input value={llmProvider} onChange={(e) => setLlmProvider(e.target.value)} />
            </label>
            <label>
              LLM Model
              <input value={llmModel} onChange={(e) => setLlmModel(e.target.value)} />
            </label>
          </div>
          <div className="wa-agent-row">
            <label>
              {t("phone.bolna.temperatureLabel")}
              <input
                type="number"
                step="0.1"
                min="0"
                max="2"
                value={temperature}
                onChange={(e) => setTemperature(Number(e.target.value))}
              />
            </label>
            <label>
              {t("phone.bolna.maxTokensLabel")}
              <input
                type="number"
                min="50"
                max="4096"
                value={maxTokens}
                onChange={(e) => setMaxTokens(Number(e.target.value))}
              />
            </label>
          </div>
        </div>
      </section>

      <section className="settings-section">
        <div className="settings-copy">
          <h3>{t("phone.bolna.transferTitle")}</h3>
          <p>When a caller asks for a human or cannot be resolved, transfer to this number with a Tanglish pre-transfer message.</p>
        </div>
        <div className="settings-fields">
          <label>
            {t("phone.bolna.transferNumberLabel")}
            <input
              value={transferNumber}
              placeholder="+919876543210"
              onChange={(e) => setTransferNumber(e.target.value)}
            />
          </label>
          <label>
            {t("phone.bolna.transferMessageLabel")}
            <textarea
              rows={2}
              maxLength={500}
              value={transferMessage}
              onChange={(e) => setTransferMessage(e.target.value)}
            />
          </label>
        </div>
      </section>

      <div className="sticky-save">
        <div className="sticky-left" style={{ display: "flex", gap: 10, alignItems: "center" }}>
          {config?.bolna_agent_id ? (
            <span className="field-help">Synced Bolna ID: <code>{config.bolna_agent_id}</code></span>
          ) : (
            <span className="field-help">Not synced with Bolna yet</span>
          )}
          {config && (
            <button type="button" className="button secondary" disabled={syncing || busy} onClick={syncNow}>
              {syncing ? <LoaderCircle className="spin" size={15} /> : <RefreshCw size={15} />} Sync now
            </button>
          )}
        </div>
        <button type="button" className="button primary" disabled={busy} onClick={save}>
          {busy ? <LoaderCircle className="spin" size={17} /> : <Save size={17} />} {t("phone.bolna.saveConfig")}
        </button>
      </div>
    </div>
  );
}
