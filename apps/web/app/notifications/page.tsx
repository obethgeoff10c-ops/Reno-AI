"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Bell, CheckCheck } from "lucide-react";
import { api } from "@/lib/api";
import { EmptyState, PageHead } from "@/components/ui";
import type { NotificationItem } from "@/types";

export default function NotificationsPage() {
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unread, setUnread] = useState(0);

  const load = async () => {
    const res = await api<{ unread_count: number; items: NotificationItem[] }>("/notifications").catch(() => ({ unread_count: 0, items: [] }));
    setItems(res.items);
    setUnread(res.unread_count);
  };

  useEffect(() => {
    load();
  }, []);

  const markRead = async (id: string) => {
    await api(`/notifications/${id}/read`, { method: "POST" });
    await load();
  };

  const markAll = async () => {
    await api("/notifications/read-all", { method: "POST" });
    await load();
  };

  return (
    <div className="page">
      <PageHead
        eyebrow="Alerts"
        title="Notification Center"
        description={`Stay on top of workflow failures, new leads, agent performance, and integration alerts. (${unread} unread)`}
        action={
          unread > 0 ? (
            <button type="button" className="button secondary" onClick={markAll}>
              <CheckCheck size={15} /> Mark all read
            </button>
          ) : undefined
        }
      />

      {!items.length ? (
        <EmptyState icon={<Bell size={20} />} title="All caught up" body="No notifications yet." />
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {items.map((n) => (
            <article key={n.id} className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", opacity: n.is_read ? 0.72 : 1 }}>
              <div>
                <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 4 }}>
                  <span className="pill">{n.category}</span>
                  <strong>{n.title}</strong>
                </div>
                {n.body && <p style={{ margin: "0 0 4px", fontSize: 13, color: "var(--muted)" }}>{n.body}</p>}
                <small style={{ color: "var(--muted)" }}>{new Date(n.created_at).toLocaleString()}</small>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                {n.link && <Link href={n.link} className="button secondary">Open</Link>}
                {!n.is_read && <button type="button" className="button primary" onClick={() => markRead(n.id)}>Mark read</button>}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
