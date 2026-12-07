"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { Brain, Check, FlaskConical, GitBranch, History, Network, Play, Plus, RotateCcw, Save, ShieldCheck, ThumbsDown, ThumbsUp, Trash2, X } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { useToast } from "@/components/toast";
import type { Agent, AgentDelegateItem, AgentEvalCase, AgentEvalRun, AgentFeedbackItem, AgentMemoryItem, AgentVersion, AuditLogEntry, GuardrailsConfig, GuardrailsTestResult } from "@/types";

const EMPTY_GUARDRAILS: GuardrailsConfig = {
  pii_redaction: false,
  prompt_injection_defense: false,
  blocked_topics: [],
  refusal_message: "",
  max_output_chars: 0,
};

export function AgentGovernanceTab({ agentId, onRestored }: { agentId: string; onRestored: () => void }) {
  const t = useT();
  const toast = useToast();

  const [guardrails, setGuardrails] = useState<GuardrailsConfig>(EMPTY_GUARDRAILS);
  const [topicsInput, setTopicsInput] = useState("");
  const [testText, setTestText] = useState("");
  const [testResult, setTestResult] = useState<GuardrailsTestResult | null>(null);

  const [versions, setVersions] = useState<AgentVersion[]>([]);
  const [versionLabel, setVersionLabel] = useState("");
  const [versionEnv, setVersionEnv] = useState<"draft" | "staging" | "production">("draft");

  const [evalCases, setEvalCases] = useState<AgentEvalCase[]>([]);
  const [evalRuns, setEvalRuns] = useState<AgentEvalRun[]>([]);
  const [evalQuestion, setEvalQuestion] = useState("");
  const [evalExpected, setEvalExpected] = useState("");
  const [evalBusy, setEvalBusy] = useState(false);

  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [memories, setMemories] = useState<AgentMemoryItem[]>([]);
  const [memKey, setMemKey] = useState("");
  const [memVal, setMemVal] = useState("");
  const [memScope, setMemScope] = useState<"agent" | "org">("agent");
  const [memTtl, setMemTtl] = useState("");
  const [delegates, setDelegates] = useState<AgentDelegateItem[]>([]);
  const [allAgents, setAllAgents] = useState<Agent[]>([]);
  const [delTargetId, setDelTargetId] = useState("");
  const [delName, setDelName] = useState("");
  const [delDesc, setDelDesc] = useState("");
  const [feedbacks, setFeedbacks] = useState<AgentFeedbackItem[]>([]);
  const [fbRating, setFbRating] = useState<"up" | "down">("down");
  const [fbComment, setFbComment] = useState("");
  const [fbQuestion, setFbQuestion] = useState("");
  const [fbAnswer, setFbAnswer] = useState("");
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(async () => {
    const [g, v, c, r, a, m, d, ag, fb] = await Promise.all([
      api<GuardrailsConfig>(`/agents/${agentId}/guardrails`),
      api<AgentVersion[]>(`/agents/${agentId}/versions`),
      api<AgentEvalCase[]>(`/agents/${agentId}/evals/cases`),
      api<AgentEvalRun[]>(`/agents/${agentId}/evals/runs`),
      api<AuditLogEntry[]>(`/audit-logs?resource_type=agent&limit=20`),
      api<AgentMemoryItem[]>(`/agents/${agentId}/memories`),
      api<AgentDelegateItem[]>(`/agents/${agentId}/delegates`),
      api<Agent[]>(`/agents`),
      api<AgentFeedbackItem[]>(`/agents/${agentId}/feedback`),
    ]);
    setGuardrails(g);
    setTopicsInput((g.blocked_topics || []).join(", "));
    setVersions(v);
    setEvalCases(c);
    setEvalRuns(r);
    setAuditLogs(a.filter((row) => row.resource_id === agentId));
    setMemories(m);
    setDelegates(d);
    setFeedbacks(fb);
    const others = ag.filter((item) => item.id !== agentId);
    setAllAgents(others);
    if (others[0] && !delTargetId) setDelTargetId(others[0].id);
  }, [agentId, delTargetId]);

  useEffect(() => {
    loadAll().catch((err) => toast.error(messageFrom(err)));
  }, [loadAll, toast]);

  async function saveGuardrails(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const blocked_topics = topicsInput.split(",").map((s) => s.trim()).filter(Boolean);
      const saved = await api<GuardrailsConfig>(`/agents/${agentId}/guardrails`, {
        method: "PUT",
        body: JSON.stringify({ ...guardrails, blocked_topics }),
      });
      setGuardrails(saved);
      toast.success(t("agents.governance.guardrailsSaved"));
      loadAll().catch(() => {});
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function runGuardrailTest() {
    if (!testText.trim()) return;
    setBusy(true);
    try {
      const res = await api<GuardrailsTestResult>(`/agents/${agentId}/guardrails/test`, {
        method: "POST",
        body: JSON.stringify({ text: testText }),
      });
      setTestResult(res);
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function saveVersion(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const created = await api<AgentVersion>(`/agents/${agentId}/versions`, {
        method: "POST",
        body: JSON.stringify({ environment: versionEnv, label: versionLabel }),
      });
      setVersions((prev) => [created, ...prev]);
      setVersionLabel("");
      toast.success(t("agents.governance.versionSaved", { version: created.version_number }));
      loadAll().catch(() => {});
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function promote(ver: AgentVersion, environment: "staging" | "production") {
    setBusy(true);
    try {
      const updated = await api<AgentVersion>(`/agents/${agentId}/versions/${ver.id}/promote`, {
        method: "POST",
        body: JSON.stringify({ environment }),
      });
      setVersions((prev) => prev.map((v) => (v.id === updated.id ? updated : v)));
      loadAll().catch(() => {});
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function rollback(ver: AgentVersion) {
    setBusy(true);
    try {
      await api<AgentVersion>(`/agents/${agentId}/versions/${ver.id}/rollback`, { method: "POST" });
      toast.success(t("agents.governance.rolledBack", { version: ver.version_number }));
      onRestored();
      loadAll().catch(() => {});
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function addEvalCase(e: FormEvent) {
    e.preventDefault();
    if (!evalQuestion.trim() || !evalExpected.trim()) return;
    setBusy(true);
    try {
      const created = await api<AgentEvalCase>(`/agents/${agentId}/evals/cases`, {
        method: "POST",
        body: JSON.stringify({ question: evalQuestion.trim(), expected_answer: evalExpected.trim(), tags: [] }),
      });
      setEvalCases((prev) => [...prev, created]);
      setEvalQuestion("");
      setEvalExpected("");
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteEvalCase(id: string) {
    await api(`/agents/${agentId}/evals/cases/${id}`, { method: "DELETE" });
    setEvalCases((prev) => prev.filter((c) => c.id !== id));
  }

  async function runEvals() {
    setEvalBusy(true);
    try {
      const run = await api<AgentEvalRun>(`/agents/${agentId}/evals/run`, { method: "POST" });
      setEvalRuns((prev) => [run, ...prev]);
      loadAll().catch(() => {});
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setEvalBusy(false);
    }
  }

  async function addMemory(e: FormEvent) {
    e.preventDefault();
    if (!memKey.trim() || !memVal.trim()) return;
    setBusy(true);
    try {
      const ttl = Number(memTtl) > 0 ? Number(memTtl) : null;
      const saved = await api<AgentMemoryItem>(`/agents/${agentId}/memories`, {
        method: "POST",
        body: JSON.stringify({ key: memKey.trim(), value: memVal.trim(), scope: memScope, ttl_days: ttl }),
      });
      setMemories((prev) => [saved, ...prev.filter((m) => m.id !== saved.id)]);
      setMemKey("");
      setMemVal("");
      setMemTtl("");
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function removeMemory(id: string) {
    await api(`/agents/${agentId}/memories/${id}`, { method: "DELETE" });
    setMemories((prev) => prev.filter((m) => m.id !== id));
  }

  async function addDelegate(e: FormEvent) {
    e.preventDefault();
    if (!delTargetId || !delName.trim()) return;
    setBusy(true);
    try {
      const created = await api<AgentDelegateItem>(`/agents/${agentId}/delegates`, {
        method: "POST",
        body: JSON.stringify({ target_agent_id: delTargetId, name: delName.trim(), description: delDesc.trim() }),
      });
      setDelegates((prev) => [...prev, created]);
      setDelName("");
      setDelDesc("");
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function removeDelegate(id: string) {
    await api(`/agents/${agentId}/delegates/${id}`, { method: "DELETE" });
    setDelegates((prev) => prev.filter((d) => d.id !== id));
  }

  async function submitFeedback(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const created = await api<AgentFeedbackItem>(`/agents/${agentId}/feedback`, {
        method: "POST",
        body: JSON.stringify({
          rating: fbRating,
          comment: fbComment.trim(),
          suggested_question: fbQuestion.trim(),
          suggested_answer: fbAnswer.trim(),
        }),
      });
      setFeedbacks((prev) => [created, ...prev]);
      setFbComment("");
      setFbQuestion("");
      setFbAnswer("");
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function applyFeedback(id: string) {
    setBusy(true);
    try {
      const updated = await api<AgentFeedbackItem>(`/agents/${agentId}/feedback/${id}/apply`, { method: "POST" });
      setFeedbacks((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
      onRestored();
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function dismissFeedback(id: string) {
    const updated = await api<AgentFeedbackItem>(`/agents/${agentId}/feedback/${id}/dismiss`, { method: "POST" });
    setFeedbacks((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
  }

  return (
    <div className="knowledge-stack">
      <section className="panel">
        <div className="panel-head">
          <div>
            <h3><ShieldCheck size={17} /> {t("agents.governance.guardrailsHeading")}</h3>
            <p>{t("agents.governance.guardrailsCopy")}</p>
          </div>
        </div>
        <form className="settings-fields" onSubmit={saveGuardrails}>
          <label className="switch-row">
            <input type="checkbox" checked={guardrails.pii_redaction} onChange={(e) => setGuardrails({ ...guardrails, pii_redaction: e.target.checked })} />
            <span>{t("agents.governance.piiRedaction")}</span>
          </label>
          <label className="switch-row">
            <input type="checkbox" checked={guardrails.prompt_injection_defense} onChange={(e) => setGuardrails({ ...guardrails, prompt_injection_defense: e.target.checked })} />
            <span>{t("agents.governance.injectionDefense")}</span>
          </label>
          <div className="form-grid">
            <label>
              {t("agents.governance.blockedTopics")}
              <input value={topicsInput} onChange={(e) => setTopicsInput(e.target.value)} placeholder={t("agents.governance.blockedTopicsPlaceholder")} />
            </label>
            <label>
              {t("agents.governance.maxOutputChars")}
              <input type="number" min={0} max={50000} value={guardrails.max_output_chars} onChange={(e) => setGuardrails({ ...guardrails, max_output_chars: Number(e.target.value) || 0 })} />
            </label>
          </div>
          <label>
            {t("agents.governance.refusalMessage")}
            <input value={guardrails.refusal_message} onChange={(e) => setGuardrails({ ...guardrails, refusal_message: e.target.value })} placeholder={t("agents.governance.refusalPlaceholder")} />
          </label>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button type="submit" className="button primary" disabled={busy}><Save size={15} /> {t("agents.governance.saveGuardrails")}</button>
          </div>
        </form>
        <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
          <input value={testText} onChange={(e) => setTestText(e.target.value)} placeholder={t("agents.governance.testInputPlaceholder")} style={{ flex: 1 }} />
          <button type="button" className="button secondary" disabled={busy || !testText.trim()} onClick={runGuardrailTest}><Play size={15} /> {t("agents.governance.testGuardrails")}</button>
        </div>
        {testResult && (
          <div className={`alert ${testResult.allowed ? "success" : "error"}`} style={{ marginTop: 10 }}>
            <strong>{testResult.allowed ? t("agents.governance.testAllowed") : t("agents.governance.testBlocked", { reason: testResult.reason || "policy" })}</strong>
            {testResult.flags.length > 0 && <small style={{ display: "block", marginTop: 4 }}>{testResult.flags.join(", ")}</small>}
            {testResult.cleaned_text !== testText && <small style={{ display: "block", marginTop: 4 }}>{testResult.cleaned_text}</small>}
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h3><GitBranch size={17} /> {t("agents.governance.versionsHeading")}</h3>
            <p>{t("agents.governance.versionsCopy")}</p>
          </div>
        </div>
        <form onSubmit={saveVersion} style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
          <input value={versionLabel} onChange={(e) => setVersionLabel(e.target.value)} placeholder={t("agents.governance.versionLabelPlaceholder")} style={{ flex: 1, minWidth: 200 }} />
          <select value={versionEnv} onChange={(e) => setVersionEnv(e.target.value as "draft" | "staging" | "production")}>
            <option value="draft">draft</option>
            <option value="staging">staging</option>
            <option value="production">production</option>
          </select>
          <button type="submit" className="button secondary" disabled={busy}><Plus size={15} /> {t("agents.governance.saveVersion")}</button>
        </form>
        <div className="documents-list">
          {versions.map((ver) => (
            <div className="document-row" key={ver.id}>
              <div>
                <strong>v{ver.version_number} <span className={`pill ${ver.environment === "production" ? "purple" : ""}`}>{ver.environment}</span></strong>
                <small>{ver.label || "—"} · {ver.created_by} · {new Date(ver.created_at).toLocaleString()}</small>
              </div>
              <div className="tools-row-actions">
                {ver.environment !== "staging" && <button type="button" className="button ghost" disabled={busy} onClick={() => promote(ver, "staging")}>{t("agents.governance.promoteStaging")}</button>}
                {ver.environment !== "production" && <button type="button" className="button ghost" disabled={busy} onClick={() => promote(ver, "production")}>{t("agents.governance.promoteProd")}</button>}
                <button type="button" className="button secondary" disabled={busy} onClick={() => rollback(ver)}><RotateCcw size={14} /> {t("agents.governance.rollback")}</button>
              </div>
            </div>
          ))}
          {!versions.length && <div className="inline-empty slim"><GitBranch size={20} /><strong>{t("agents.governance.noVersions")}</strong></div>}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h3><FlaskConical size={17} /> {t("agents.governance.evalsHeading")}</h3>
            <p>{t("agents.governance.evalsCopy")}</p>
          </div>
          <button type="button" className="button primary" disabled={evalBusy || !evalCases.length} onClick={runEvals}>
            <Play size={15} /> {evalBusy ? t("agents.governance.runningEvals") : t("agents.governance.runEvals")}
          </button>
        </div>
        <form className="qa-form" onSubmit={addEvalCase}>
          <input value={evalQuestion} onChange={(e) => setEvalQuestion(e.target.value)} placeholder={t("agents.governance.evalQuestionPlaceholder")} required />
          <textarea rows={2} value={evalExpected} onChange={(e) => setEvalExpected(e.target.value)} placeholder={t("agents.governance.evalExpectedPlaceholder")} required />
          <button type="submit" className="button secondary align-start" disabled={busy}><Plus size={15} /> {t("agents.governance.addEvalCase")}</button>
        </form>
        <div className="qa-list">
          {evalCases.map((c) => (
            <div className="qa-item" key={c.id}>
              <div><strong>{c.question}</strong><small>{c.expected_answer}</small></div>
              <button type="button" className="icon-button danger-icon" onClick={() => deleteEvalCase(c.id)}><Trash2 size={15} /></button>
            </div>
          ))}
          {!evalCases.length && <div className="inline-empty slim"><FlaskConical size={20} /><strong>{t("agents.governance.noEvalCases")}</strong></div>}
        </div>
        {evalRuns.length > 0 && (
          <div className="documents-list" style={{ marginTop: 12 }}>
            {evalRuns.slice(0, 5).map((run) => (
              <div className="document-row" key={run.id}>
                <div>
                  <strong>{t("agents.governance.evalRunSummary", { passed: run.passed_cases, total: run.total_cases, score: run.avg_score.toFixed(2) })}</strong>
                  <small>{run.created_by} · {new Date(run.created_at).toLocaleString()}</small>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h3><Brain size={17} /> {t("agents.governance.memoryHeading")}</h3>
            <p>{t("agents.governance.memoryCopy")}</p>
          </div>
        </div>
        <form onSubmit={addMemory} style={{ display: "grid", gap: 8, marginBottom: 12 }}>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input value={memKey} onChange={(e) => setMemKey(e.target.value)} placeholder={t("agents.governance.memoryKeyPlaceholder")} required style={{ flex: 1, minWidth: 160 }} />
            <select value={memScope} onChange={(e) => setMemScope(e.target.value as "agent" | "org")}>
              <option value="agent">{t("agents.governance.memoryScopeAgent")}</option>
              <option value="org">{t("agents.governance.memoryScopeOrg")}</option>
            </select>
            <input type="number" min={1} max={3650} value={memTtl} onChange={(e) => setMemTtl(e.target.value)} placeholder={t("agents.governance.memoryTtlPlaceholder")} style={{ width: 150 }} />
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <input value={memVal} onChange={(e) => setMemVal(e.target.value)} placeholder={t("agents.governance.memoryValuePlaceholder")} required style={{ flex: 1 }} />
            <button type="submit" className="button secondary" disabled={busy}><Plus size={15} /> {t("agents.governance.memoryAdd")}</button>
          </div>
        </form>
        <div className="documents-list">
          {memories.map((m) => (
            <div className="document-row" key={m.id}>
              <div>
                <strong>{m.key} <span className="pill">{m.agent_id ? t("agents.governance.memoryScopeAgent") : t("agents.governance.memoryScopeOrg")}</span></strong>
                <small>{m.value}{m.expires_at ? ` · TTL ${new Date(m.expires_at).toLocaleDateString()}` : ""}</small>
              </div>
              <button type="button" className="icon-button danger-icon" onClick={() => removeMemory(m.id)}><Trash2 size={15} /></button>
            </div>
          ))}
          {!memories.length && <div className="inline-empty slim"><Brain size={20} /><strong>{t("agents.governance.noMemories")}</strong></div>}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h3><Network size={17} /> {t("agents.governance.delegatesHeading")}</h3>
            <p>{t("agents.governance.delegatesCopy")}</p>
          </div>
        </div>
        {allAgents.length > 0 && (
          <form onSubmit={addDelegate} style={{ display: "grid", gap: 8, marginBottom: 12 }}>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <select value={delTargetId} onChange={(e) => setDelTargetId(e.target.value)} style={{ flex: 1, minWidth: 160 }}>
                {allAgents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
              <input value={delName} onChange={(e) => setDelName(e.target.value)} placeholder={t("agents.governance.delegateNamePlaceholder")} required style={{ flex: 1, minWidth: 160 }} />
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <input value={delDesc} onChange={(e) => setDelDesc(e.target.value)} placeholder={t("agents.governance.delegateDescPlaceholder")} style={{ flex: 1 }} />
              <button type="submit" className="button secondary" disabled={busy}><Plus size={15} /> {t("agents.governance.delegateAdd")}</button>
            </div>
          </form>
        )}
        <div className="documents-list">
          {delegates.map((d) => {
            const targetName = allAgents.find((a) => a.id === d.target_agent_id)?.name || d.target_agent_id;
            return (
              <div className="document-row" key={d.id}>
                <div>
                  <strong>delegate_{d.name} → {targetName}</strong>
                  <small>{d.description || "—"}</small>
                </div>
                <button type="button" className="icon-button danger-icon" onClick={() => removeDelegate(d.id)}><Trash2 size={15} /></button>
              </div>
            );
          })}
          {!delegates.length && <div className="inline-empty slim"><Network size={20} /><strong>{t("agents.governance.noDelegates")}</strong></div>}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h3><ThumbsUp size={17} /> {t("agents.governance.feedbackHeading")}</h3>
            <p>{t("agents.governance.feedbackCopy")}</p>
          </div>
        </div>
        <form onSubmit={submitFeedback} style={{ display: "grid", gap: 8, marginBottom: 12 }}>
          <div style={{ display: "flex", gap: 8 }}>
            <button type="button" className={fbRating === "up" ? "button primary" : "button secondary"} onClick={() => setFbRating("up")}><ThumbsUp size={14} /></button>
            <button type="button" className={fbRating === "down" ? "button primary" : "button secondary"} onClick={() => setFbRating("down")}><ThumbsDown size={14} /></button>
            <input value={fbComment} onChange={(e) => setFbComment(e.target.value)} placeholder={t("agents.governance.feedbackCommentPlaceholder")} style={{ flex: 1 }} />
          </div>
          <div className="form-grid">
            <input value={fbQuestion} onChange={(e) => setFbQuestion(e.target.value)} placeholder={t("agents.governance.feedbackQuestionPlaceholder")} />
            <input value={fbAnswer} onChange={(e) => setFbAnswer(e.target.value)} placeholder={t("agents.governance.feedbackAnswerPlaceholder")} />
          </div>
          <button type="submit" className="button secondary align-start" disabled={busy}><Plus size={15} /> {t("agents.governance.feedbackSubmit")}</button>
        </form>
        <div className="documents-list">
          {feedbacks.map((fb) => (
            <div className="document-row" key={fb.id}>
              <div>
                <strong>{fb.rating === "up" ? "👍" : "👎"} {fb.comment || fb.suggested_question || "—"} <span className="pill">{fb.status}</span></strong>
                {fb.suggested_question && <small>{fb.suggested_question} → {fb.suggested_answer}</small>}
              </div>
              {fb.status === "pending" && (
                <div className="tools-row-actions">
                  {fb.suggested_question && fb.suggested_answer && (
                    <button type="button" className="button secondary" disabled={busy} onClick={() => applyFeedback(fb.id)}><Check size={14} /> {t("agents.governance.feedbackApply")}</button>
                  )}
                  <button type="button" className="button ghost" disabled={busy} onClick={() => dismissFeedback(fb.id)}><X size={14} /> {t("agents.governance.feedbackDismiss")}</button>
                </div>
              )}
            </div>
          ))}
          {!feedbacks.length && <div className="inline-empty slim"><ThumbsUp size={20} /><strong>{t("agents.governance.noFeedback")}</strong></div>}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h3><History size={17} /> {t("agents.governance.auditHeading")}</h3>
            <p>{t("agents.governance.auditCopy")}</p>
          </div>
        </div>
        <div className="documents-list">
          {auditLogs.map((log) => (
            <div className="document-row" key={log.id}>
              <div>
                <strong>{log.action}</strong>
                <small>{log.user_email} · {new Date(log.created_at).toLocaleString()}</small>
              </div>
            </div>
          ))}
          {!auditLogs.length && <div className="inline-empty slim"><History size={20} /><strong>{t("agents.governance.noAuditLogs")}</strong></div>}
        </div>
      </section>
    </div>
  );
}
