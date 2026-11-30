"""Integration tests for RENO AI enterprise ecosystem features."""

from fastapi.testclient import TestClient


def test_enterprise_workflows_crm_campaigns_team_notifications(authenticated_client: TestClient):
    # 1. Automation Workflow create, update, run, clone
    wf = authenticated_client.post(
        "/api/workflows",
        json={
            "name": "Lead Nurture",
            "trigger_type": "manual",
            "graph": {
                "nodes": [
                    {"id": "n1", "type": "trigger", "label": "Start", "x": 10, "y": 10},
                    {"id": "n2", "type": "notification", "label": "Notify Team", "x": 200, "y": 10, "config": {"title": "Lead arrived"}},
                ],
                "edges": [{"id": "e1", "source": "n1", "target": "n2"}],
            },
        },
    )
    assert wf.status_code == 201
    wf_id = wf.json()["id"]

    run = authenticated_client.post(f"/api/workflows/{wf_id}/run", json={"lead": "Acme"})
    assert run.status_code == 200
    assert run.json()["status"] == "completed"

    cloned = authenticated_client.post(f"/api/workflows/{wf_id}/clone")
    assert cloned.status_code == 201

    # 2. Integrations Hub lists catalog & never marks invalid credentials connected
    hub = authenticated_client.get("/api/integrations-hub")
    assert hub.status_code == 200
    assert len(hub.json()) >= 18
    bad_conn = authenticated_client.post(
        "/api/integrations-hub/notion/connect",
        json={"credentials": {"api_key": ""}},
    )
    assert bad_conn.status_code == 422

    # 3. CRM Deals & Tasks
    deal = authenticated_client.post("/api/crm/deals", json={"title": "Enterprise Plan", "value_usd": 5000})
    assert deal.status_code == 201
    task = authenticated_client.post("/api/crm/tasks", json={"title": "Send proposal"})
    assert task.status_code == 201

    # 4. Campaigns require explicit consent confirmation
    camp = authenticated_client.post("/api/campaigns", json={"name": "Q4 Launch", "channel": "email"})
    assert camp.status_code == 201
    camp_id = camp.json()["id"]
    unapproved = authenticated_client.post(f"/api/campaigns/{camp_id}/approve", json={"consent_confirmed": False})
    assert unapproved.status_code == 422
    approved = authenticated_client.post(f"/api/campaigns/{camp_id}/approve", json={"consent_confirmed": True})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    # 5. Team RBAC & Invites + Notifications
    invite = authenticated_client.post(
        "/api/team/invites",
        json={"email": "alex@prisma.com", "rbac_role": "manager", "department": "Sales"},
    )
    assert invite.status_code == 201
    notifs = authenticated_client.get("/api/notifications")
    assert notifs.status_code == 200
    assert notifs.json()["unread_count"] >= 1
