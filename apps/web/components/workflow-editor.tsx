"use client";

import { MouseEvent, useRef, useState } from "react";
import { ArrowRight, Bot, Cpu, Database, GitBranch, Play, Plus, Save, ShieldCheck, Trash2, Users, Wrench } from "lucide-react";
import type { WorkflowEdge, WorkflowGraph, WorkflowNode, WorkflowNodeType } from "@/types";

const PALETTE: { type: WorkflowNodeType; label: string; color: string; icon: typeof Bot }[] = [
  { type: "trigger", label: "Trigger", color: "#0284c7", icon: Play },
  { type: "ai_agent", label: "AI Agent", color: "#6366f1", icon: Cpu },
  { type: "knowledge", label: "Knowledge RAG", color: "#0d9488", icon: Database },
  { type: "condition", label: "Condition", color: "#9333ea", icon: GitBranch },
  { type: "api_request", label: "API Request", color: "#d97706", icon: Wrench },
  { type: "delay", label: "Delay", color: "#64748b", icon: Play },
  { type: "database", label: "Database", color: "#0f766e", icon: Database },
  { type: "email", label: "Email", color: "#2563eb", icon: Bot },
  { type: "whatsapp", label: "WhatsApp", color: "#16a34a", icon: Bot },
  { type: "notification", label: "Notification", color: "#f59e0b", icon: ShieldCheck },
  { type: "approval", label: "Human Approval", color: "#e11d48", icon: ShieldCheck },
  { type: "transform", label: "Transform", color: "#7c3aed", icon: Wrench },
  { type: "loop", label: "Loop / Branch", color: "#0891b2", icon: GitBranch },
  { type: "handoff", label: "Agent Handoff", color: "#2563eb", icon: Users },
  { type: "response", label: "Send Reply", color: "#16a34a", icon: Bot },
];

const DEFAULT_GRAPH: { nodes: WorkflowNode[]; edges: WorkflowEdge[] } = {
  nodes: [
    { id: "n1", type: "trigger", label: "Inbound Message", x: 40, y: 120 },
    { id: "n2", type: "knowledge", label: "Search Knowledge Base", x: 250, y: 120 },
    { id: "n3", type: "llm", label: "AI Reasoning + Tools", x: 470, y: 120 },
    { id: "n4", type: "response", label: "Send Reply", x: 690, y: 120 },
  ],
  edges: [
    { id: "e1", source: "n1", target: "n2" },
    { id: "e2", source: "n2", target: "n3" },
    { id: "e3", source: "n3", target: "n4" },
  ],
};

export function WorkflowEditor({
  initialGraph,
  onSave,
  saving,
}: {
  initialGraph?: WorkflowGraph;
  onSave: (graph: WorkflowGraph) => Promise<void>;
  saving?: boolean;
}) {
  const [nodes, setNodes] = useState<WorkflowNode[]>(
    initialGraph?.nodes?.length ? initialGraph.nodes : DEFAULT_GRAPH.nodes
  );
  const [edges, setEdges] = useState<WorkflowEdge[]>(
    initialGraph?.edges?.length ? initialGraph.edges : DEFAULT_GRAPH.edges
  );
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [connectFrom, setConnectFrom] = useState<string | null>(null);
  const dragRef = useRef<{ id: string; startX: number; startY: number; origX: number; origY: number } | null>(null);

  const selectedNode = nodes.find((n) => n.id === selectedId) || null;

  const addNode = (type: WorkflowNodeType, label: string) => {
    const id = `n_${Date.now().toString(36)}`;
    const next: WorkflowNode = {
      id,
      type,
      label,
      x: 80 + ((nodes.length * 45) % 420),
      y: 60 + ((nodes.length * 35) % 200),
      config: {},
    };
    setNodes((prev) => [...prev, next]);
    setSelectedId(id);
  };

  const removeNode = (id: string) => {
    setNodes((prev) => prev.filter((n) => n.id !== id));
    setEdges((prev) => prev.filter((e) => e.source !== id && e.target !== id));
    if (selectedId === id) setSelectedId(null);
  };

  const handleMouseDown = (e: MouseEvent, node: WorkflowNode) => {
    if (connectFrom) {
      if (connectFrom !== node.id) {
        const exists = edges.some((ed) => ed.source === connectFrom && ed.target === node.id);
        if (!exists) {
          setEdges((prev) => [...prev, { id: `e_${Date.now().toString(36)}`, source: connectFrom, target: node.id }]);
        }
      }
      setConnectFrom(null);
      return;
    }
    setSelectedId(node.id);
    dragRef.current = { id: node.id, startX: e.clientX, startY: e.clientY, origX: node.x, origY: node.y };
  };

  const handleMouseMove = (e: MouseEvent) => {
    if (!dragRef.current) return;
    const { id, startX, startY, origX, origY } = dragRef.current;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    setNodes((prev) =>
      prev.map((n) => (n.id === id ? { ...n, x: Math.max(10, origX + dx), y: Math.max(10, origY + dy) } : n))
    );
  };

  const handleMouseUp = () => {
    dragRef.current = null;
  };

  const metaFor = (type: WorkflowNodeType) => PALETTE.find((p) => p.type === type) || PALETTE[0];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {PALETTE.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.type}
                type="button"
                className="button secondary"
                onClick={() => addNode(item.type, item.label)}
                style={{ fontSize: 12, padding: "6px 10px" }}
              >
                <Plus size={12} /> <Icon size={13} style={{ color: item.color }} /> {item.label}
              </button>
            );
          })}
        </div>
        <button
          type="button"
          className="button primary"
          disabled={saving}
          onClick={() => onSave({ nodes, edges })}
        >
          <Save size={15} /> {saving ? "Saving…" : "Save Workflow"}
        </button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: selectedNode ? "1fr 280px" : "1fr", gap: 16 }}>
        <div
          onMouseMove={handleMouseMove}
          onMouseUp={handleMouseUp}
          onMouseLeave={handleMouseUp}
          style={{
            position: "relative",
            height: 440,
            borderRadius: 12,
            border: "1px solid var(--border)",
            background: "radial-gradient(circle, rgba(148,163,184,0.18) 1px, transparent 1px)",
            backgroundSize: "20px 20px",
            overflow: "auto",
            userSelect: "none",
          }}
        >
          <svg style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}>
            {edges.map((edge) => {
              const src = nodes.find((n) => n.id === edge.source);
              const tgt = nodes.find((n) => n.id === edge.target);
              if (!src || !tgt) return null;
              const x1 = src.x + 170;
              const y1 = src.y + 30;
              const x2 = tgt.x;
              const y2 = tgt.y + 30;
              const cx = (x1 + x2) / 2;
              return (
                <path
                  key={edge.id}
                  d={`M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}`}
                  fill="none"
                  stroke="var(--accent, #075985)"
                  strokeWidth={2}
                  strokeOpacity={0.7}
                />
              );
            })}
          </svg>

          {nodes.map((node) => {
            const meta = metaFor(node.type);
            const Icon = meta.icon;
            const isSelected = node.id === selectedId;
            const isConnecting = connectFrom === node.id;
            return (
              <div
                key={node.id}
                onMouseDown={(e) => handleMouseDown(e, node)}
                style={{
                  position: "absolute",
                  left: node.x,
                  top: node.y,
                  width: 170,
                  padding: "10px 12px",
                  borderRadius: 10,
                  background: "var(--surface, #fff)",
                  border: isSelected ? `2px solid ${meta.color}` : "1px solid var(--border)",
                  boxShadow: "0 4px 12px rgba(15, 23, 42, 0.08)",
                  cursor: connectFrom ? "crosshair" : "grab",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 4 }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 11, fontWeight: 600, color: meta.color, textTransform: "uppercase" }}>
                    <Icon size={12} /> {node.type}
                  </span>
                  <button
                    type="button"
                    title="Connect to another node"
                    onClick={(e) => {
                      e.stopPropagation();
                      setConnectFrom(isConnecting ? null : node.id);
                    }}
                    style={{
                      background: isConnecting ? meta.color : "transparent",
                      color: isConnecting ? "#fff" : "var(--muted)",
                      border: "1px solid var(--border)",
                      borderRadius: 6,
                      padding: "2px 5px",
                      cursor: "pointer",
                      fontSize: 10,
                    }}
                  >
                    <ArrowRight size={10} />
                  </button>
                </div>
                <div style={{ fontSize: 13, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {node.label}
                </div>
              </div>
            );
          })}
        </div>

        {selectedNode && (
          <aside className="panel" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ fontSize: 14 }}>Node Inspector</strong>
              <button type="button" className="button secondary" onClick={() => removeNode(selectedNode.id)} style={{ padding: "4px 8px" }}>
                <Trash2 size={13} />
              </button>
            </div>
            <label className="field">
              <span>Label</span>
              <input
                className="input"
                value={selectedNode.label}
                onChange={(e) =>
                  setNodes((prev) => prev.map((n) => (n.id === selectedNode.id ? { ...n, label: e.target.value } : n)))
                }
              />
            </label>
            <label className="field">
              <span>Notes / Condition</span>
              <textarea
                className="input"
                rows={3}
                value={String(selectedNode.config?.note || "")}
                onChange={(e) =>
                  setNodes((prev) =>
                    prev.map((n) =>
                      n.id === selectedNode.id ? { ...n, config: { ...(n.config || {}), note: e.target.value } } : n
                    )
                  )
                }
              />
            </label>
            <div style={{ fontSize: 12, color: "var(--muted)" }}>
              Outgoing connections:{" "}
              {edges.filter((e) => e.source === selectedNode.id).length}
            </div>
            {edges
              .filter((e) => e.source === selectedNode.id)
              .map((edge) => {
                const target = nodes.find((n) => n.id === edge.target);
                return (
                  <div key={edge.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12 }}>
                    <span>→ {target?.label || edge.target}</span>
                    <button
                      type="button"
                      className="button secondary"
                      style={{ padding: "2px 6px", fontSize: 11 }}
                      onClick={() => setEdges((prev) => prev.filter((x) => x.id !== edge.id))}
                    >
                      Remove
                    </button>
                  </div>
                );
              })}
          </aside>
        )}
      </div>
    </div>
  );
}
