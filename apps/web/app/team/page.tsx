"use client";

import { FormEvent, useEffect, useState } from "react";
import { MailPlus, Shield, Trash2 } from "lucide-react";
import { api, messageFrom } from "@/lib/api";
import { PageHead } from "@/components/ui";
import { useToast } from "@/components/toast";
import type { TeamMemberItem } from "@/types";

const ROLES = ["owner", "admin", "manager", "agent", "viewer"] as const;

export default function TeamPage() {
  const toast = useToast();
  const [members, setMembers] = useState<TeamMemberItem[]>([]);
  const [invites, setInvites] = useState<{ id: string; email: string; rbac_role: string; department: string; status: string }[]>([]);
  const [activity, setActivity] = useState<{ id: string; action: string; target_type: string; detail: string; created_at: string }[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("agent");
  const [department, setDepartment] = useState("");

  const load = async () => {
    const [m, i, a] = await Promise.all([
      api<TeamMemberItem[]>("/team/members").catch(() => []),
      api<typeof invites>("/team/invites").catch(() => []),
      api<typeof activity>("/team/activity").catch(() => []),
    ]);
    setMembers(m);
    setInvites(i);
    setActivity(a);
  };

  useEffect(() => {
    load();
  }, []);

  const invite = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api("/team/invites", { method: "POST", body: JSON.stringify({ email: email.trim(), rbac_role: role, department: department.trim() }) });
      setEmail(""); setDepartment("");
      toast.success("Invitation created");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  const changeRole = async (id: string, rbac_role: string) => {
    try {
      await api(`/team/members/${id}`, { method: "PATCH", body: JSON.stringify({ rbac_role }) });
      toast.success("Role updated");
      await load();
    } catch (err) {
      toast.error(messageFrom(err));
    }
  };

  return (
    <div className="page">
      <PageHead eyebrow="Collaboration" title="Team & Role-Based Access Control" description="Invite team members, manage Owner/Admin/Manager/Agent/Viewer permissions, and review workspace audit logs." />

      <section className="panel" style={{ marginBottom: 20 }}>
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}><Shield size={15} style={{ marginRight: 6 }} /> Team Members ({members.length})</h2>
        <div className="table-shell">
          <table className="data-table">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th></tr></thead>
            <tbody>
              {members.map((m) => (
                <tr key={m.id}>
                  <td><strong>{m.name}</strong></td>
                  <td>{m.email}</td>
                  <td>
                    <select className="input" style={{ width: 150 }} value={m.rbac_role} onChange={(e) => changeRole(m.id, e.target.value)}>
                      {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" style={{ marginBottom: 20 }}>
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}><MailPlus size={15} style={{ marginRight: 6 }} /> Invite Member</h2>
        <form onSubmit={invite} style={{ display: "flex", gap: 8, marginBottom: 14, flexWrap: "wrap" }}>
          <input className="input" style={{ flex: "1 1 220px" }} type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="colleague@company.com" required />
          <input className="input" style={{ width: 160 }} value={department} onChange={(e) => setDepartment(e.target.value)} placeholder="Department (e.g. Sales)" />
          <select className="input" style={{ width: 140 }} value={role} onChange={(e) => setRole(e.target.value)}>
            {ROLES.filter((r) => r !== "owner").map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
          <button type="submit" className="button primary">Send Invite</button>
        </form>
        {invites.map((inv) => (
          <div key={inv.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "6px 0", fontSize: 13 }}>
            <span><strong>{inv.email}</strong> · {inv.rbac_role} {inv.department ? `(${inv.department})` : ""}</span>
            <button type="button" className="button secondary" onClick={() => api(`/team/invites/${inv.id}`, { method: "DELETE" }).then(load)}><Trash2 size={13} /></button>
          </div>
        ))}
      </section>

      <section className="panel">
        <h2 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 600 }}>Activity Audit Log</h2>
        <div className="table-shell">
          <table className="data-table">
            <thead><tr><th>Action</th><th>Target</th><th>Detail</th><th>Time</th></tr></thead>
            <tbody>
              {activity.map((a) => (
                <tr key={a.id}>
                  <td><code>{a.action}</code></td>
                  <td>{a.target_type}</td>
                  <td>{a.detail}</td>
                  <td>{new Date(a.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
