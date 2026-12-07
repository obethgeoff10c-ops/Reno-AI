"use client";

import { useState } from "react";
import { Sparkles, X } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { useToast } from "@/components/toast";

interface CopilotDraftResult {
  summary: string;
  primary_draft: string;
  alternatives: string[];
  verify_required: boolean;
}

export function InboxCopilotBar({
  conversationId,
  disabled,
  onAcceptDraft,
}: {
  conversationId: string;
  disabled?: boolean;
  onAcceptDraft: (text: string) => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState<CopilotDraftResult | null>(null);

  async function requestDraft() {
    setBusy(true);
    try {
      const res = await api<CopilotDraftResult>(`/phase12/inbox/${conversationId}/copilot-draft`, {
        method: "POST",
      });
      setDraft(res);
    } catch (err) {
      toast.error(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="mx-3 mb-2 rounded-lg border px-3 py-2 text-xs"
      style={{ background: "var(--surface-2)", borderColor: "var(--line)" }}
    >
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          disabled={disabled || busy}
          onClick={() => void requestDraft()}
          className="inline-flex items-center gap-1.5 font-medium"
          style={{ color: "var(--accent-text)" }}
        >
          <Sparkles size={14} strokeWidth={1.5} />
          {busy ? "Drafting reply..." : "Copilot draft & summary"}
        </button>
        {draft && (
          <button
            type="button"
            onClick={() => setDraft(null)}
            aria-label="Dismiss draft"
            style={{ color: "var(--muted)" }}
          >
            <X size={14} strokeWidth={1.5} />
          </button>
        )}
      </div>

      {draft && (
        <div className="mt-2 space-y-2 border-t pt-2" style={{ borderColor: "var(--line)" }}>
          <p style={{ color: "var(--muted)" }}>{draft.summary}</p>
          <div
            className="flex flex-col gap-2 rounded-md border p-2 sm:flex-row sm:items-center sm:justify-between"
            style={{ background: "var(--surface)", borderColor: "var(--line)" }}
          >
            <p style={{ color: "var(--ink)" }}>{draft.primary_draft}</p>
            <button
              type="button"
              onClick={() => {
                onAcceptDraft(draft.primary_draft);
                setDraft(null);
              }}
              className="shrink-0 rounded px-2.5 py-1 font-medium text-white"
              style={{ background: "var(--accent)" }}
            >
              Use draft
            </button>
          </div>
          {draft.verify_required && (
            <p style={{ color: "var(--amber-text)" }}>
              No direct Q&amp;A match found — verify details before sending.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
