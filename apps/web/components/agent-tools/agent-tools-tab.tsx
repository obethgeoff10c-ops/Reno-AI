"use client";

import { useState } from "react";
import { Pencil, Play, Plus, Server, Trash2, Wrench, X, Zap } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { useToast } from "@/components/toast";
import { ConfirmModal } from "@/components/confirm-modal";
import type { AgentTool, HttpToolTestResult } from "@/types";
import { HttpToolModal } from "./http-tool-modal";
import { McpServerModal } from "./mcp-server-modal";

export function AgentToolsTab({ agentId, tools, onToolsChange }: {
  agentId: string;
  tools: AgentTool[];
  onToolsChange: (tools: AgentTool[]) => void;
}) {
  const t = useT();
  const toast = useToast();
  // null = closed, "new" = create, otherwise the tool being edited.
  const [httpModal, setHttpModal] = useState<AgentTool | "new" | null>(null);
  const [mcpModal, setMcpModal] = useState<AgentTool | "new" | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<AgentTool | null>(null);
  const [testingTool, setTestingTool] = useState<AgentTool | null>(null);
  const [testArgs, setTestArgs] = useState("{}");
  const [testBusy, setTestBusy] = useState(false);
  const [testResult, setTestResult] = useState<HttpToolTestResult | null>(null);

  function openTest(tool: AgentTool) {
    const sample: Record<string, string> = {};
    for (const p of [...(tool.query_params || []), ...(tool.body_params || [])]) {
      if (p?.name) sample[p.name] = "";
    }
    setTestingTool(tool);
    setTestArgs(JSON.stringify(sample, null, 2));
    setTestResult(null);
  }

  async function runHttpTest() {
    if (!testingTool) return;
    let parsed: Record<string, unknown>;
    try {
      const raw = JSON.parse(testArgs || "{}");
      if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Error("not-object");
      parsed = raw;
    } catch {
      toast.error(t("tools.http.testInvalidJson"));
      return;
    }
    setTestBusy(true);
    try {
      const result = await api<HttpToolTestResult>(`/agents/${agentId}/tools/${testingTool.id}/test`, {
        method: "POST",
        body: JSON.stringify({ args: parsed }),
      });
      setTestResult(result);
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setTestBusy(false);
    }
  }

  function saved(tool: AgentTool) {
    onToolsChange(
      tools.some((item) => item.id === tool.id)
        ? tools.map((item) => (item.id === tool.id ? tool : item))
        : [...tools, tool],
    );
  }

  async function toggle(tool: AgentTool) {
    try {
      const updated = await api<AgentTool>(`/agents/${agentId}/tools/${tool.id}`, { method: "PATCH", body: JSON.stringify({ enabled: !tool.enabled }) });
      onToolsChange(tools.map((item) => (item.id === tool.id ? updated : item)));
    } catch (err) { toast.error(messageFrom(err)); }
  }

  // Errors stay inside the confirm modal so the user can read them and retry.
  async function remove(tool: AgentTool) {
    await api(`/agents/${agentId}/tools/${tool.id}`, { method: "DELETE" });
    onToolsChange(tools.filter((item) => item.id !== tool.id));
  }

  return (
    <section className="panel tools-panel">
      <div className="panel-head">
        <div><h3>{t("tools.heading")}</h3><p>{t("tools.copy")}</p></div>
        <div className="tools-actions">
          <button className="button secondary" onClick={() => setMcpModal("new")}><Server size={15} /> {t("tools.addMcp")}</button>
          <button className="button primary" onClick={() => setHttpModal("new")}><Plus size={15} /> {t("tools.addHttp")}</button>
        </div>
      </div>
      <div className="documents-list">
        {tools.map((tool) => (
          <div className="document-row" key={tool.id}>
            <span className={`document-icon ${tool.enabled ? "" : "error"}`}>{tool.type === "http" ? <Zap size={18} /> : <Server size={18} />}</span>
            <div>
              <strong>{tool.name} <span className="pill">{tool.type === "http" ? `${t("tools.badgeHttp")} · ${tool.http_method}` : t("tools.badgeMcp")}</span></strong>
              <small>{tool.type === "mcp" ? `${tool.url} · ${tool.enabled_tools ? t("tools.mcpToolsEnabled", { enabled: tool.enabled_tools.length, count: tool.cached_tools.length }) : t("tools.mcpToolCount", { count: tool.cached_tools.length })}` : tool.description || tool.url}</small>
            </div>
            <label className="switch-row compact tool-switch" title={t("tools.enabled")}>
              <input type="checkbox" checked={tool.enabled} onChange={() => toggle(tool)} />
            </label>
            <div className="tools-row-actions">
              {tool.type === "http" && (
                <button className="icon-button" onClick={() => openTest(tool)} title={t("tools.http.testTool")}><Play size={15} /></button>
              )}
              <button className="icon-button" onClick={() => (tool.type === "http" ? setHttpModal(tool) : setMcpModal(tool))} title={t("tools.edit")}><Pencil size={15} /></button>
              <button className="icon-button danger-icon" onClick={() => setConfirmDelete(tool)} title={t("tools.delete")}><Trash2 size={15} /></button>
            </div>
          </div>
        ))}
        {!tools.length && (
          <div className="inline-empty slim">
            <Wrench size={22} />
            <div><strong>{t("tools.emptyTitle")}</strong><span>{t("tools.emptyHint")}</span></div>
          </div>
        )}
      </div>
      <HttpToolModal agentId={agentId} tool={httpModal === "new" ? null : httpModal} open={httpModal !== null} onClose={() => setHttpModal(null)} onSaved={saved} />
      <McpServerModal agentId={agentId} tool={mcpModal === "new" ? null : mcpModal} open={mcpModal !== null} onClose={() => setMcpModal(null)} onSaved={saved} />
      {testingTool && (
        <div className="modal-backdrop" onClick={() => setTestingTool(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>{t("tools.http.testTitle", { name: testingTool.name })}</h3>
              <button type="button" className="icon-button" onClick={() => setTestingTool(null)} aria-label={t("tools.form.cancel")}><X size={16} /></button>
            </div>
            <label className="field">
              <span>{t("tools.http.testArgs")}</span>
              <textarea rows={5} value={testArgs} onChange={(e) => setTestArgs(e.target.value)} spellCheck={false} />
            </label>
            {testResult && (
              <div className={`alert ${testResult.ok ? "success" : "error"}`} style={{ marginTop: 12 }}>
                <strong>{testResult.ok ? t("tools.http.testPassed", { ms: testResult.duration_ms }) : t("tools.http.testFailed", { ms: testResult.duration_ms })}</strong>
                <pre style={{ marginTop: 6, maxHeight: 200, overflow: "auto", whiteSpace: "pre-wrap", fontSize: 12 }}>{testResult.output}</pre>
              </div>
            )}
            <div className="modal-actions">
              <button type="button" className="button secondary" onClick={() => setTestingTool(null)}>{t("tools.form.cancel")}</button>
              <button type="button" className="button primary" disabled={testBusy} onClick={runHttpTest}>
                {testBusy ? t("tools.http.testRunning") : t("tools.http.testRun")}
              </button>
            </div>
          </div>
        </div>
      )}
      {confirmDelete && <ConfirmModal
        title={t("tools.confirmDelete", { name: confirmDelete.name })}
        confirmLabel={t("tools.delete")}
        cancelLabel={t("tools.form.cancel")}
        confirmIcon={<Trash2 size={15} />}
        onConfirm={() => remove(confirmDelete)}
        onClose={() => setConfirmDelete(null)}
      />}
    </section>
  );
}
