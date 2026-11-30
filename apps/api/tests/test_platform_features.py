"""Integration tests for RENO AI platform capabilities."""

from fastapi.testclient import TestClient


def _create_client_and_agent(authenticated_client: TestClient) -> tuple[dict, dict]:
    c_resp = authenticated_client.post(
        "/api/clients",
        json={"name": "Acme Corp", "industry": "saas", "timezone": "UTC"},
    )
    assert c_resp.status_code == 201
    client_row = c_resp.json()
    a_resp = authenticated_client.post(
        "/api/agents",
        json={
            "client_id": client_row["id"],
            "name": "Acme Support",
            "role": "support",
            "status": "draft",
            "provider": "openrouter",
            "model": "openai/gpt-5.6-luna",
            "memory_enabled": True,
        },
    )
    assert a_resp.status_code == 201
    return client_row, a_resp.json()


def test_agent_versioning_clone_export_import(authenticated_client: TestClient):
    client_row, agent = _create_client_and_agent(authenticated_client)
    agent_id = agent["id"]

    # Update agent -> creates a version snapshot
    patch_resp = authenticated_client.patch(
        f"/api/agents/{agent_id}",
        json={"name": "Acme Support v2", "change_note": "Renamed agent", "status": "published"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Acme Support v2"

    versions = authenticated_client.get(f"/api/agents/{agent_id}/versions")
    assert versions.status_code == 200
    assert len(versions.json()) == 1
    v1_id = versions.json()[0]["id"]

    # Rollback to v1
    rb = authenticated_client.post(f"/api/agents/{agent_id}/versions/{v1_id}/rollback")
    assert rb.status_code == 200
    assert rb.json()["name"] == "Acme Support"

    # Clone & Export/Import
    cloned = authenticated_client.post(f"/api/agents/{agent_id}/clone", json={"name": "Acme Clone"})
    assert cloned.status_code == 201
    assert cloned.json()["name"] == "Acme Clone"

    bundle = authenticated_client.get(f"/api/agents/{agent_id}/export").json()
    assert bundle["format"] == "reno-agent-v1"
    imported = authenticated_client.post(
        "/api/agents/import",
        json={"client_id": client_row["id"], "bundle": bundle},
    )
    assert imported.status_code == 201


def test_memory_collections_marketplace_and_developer_api(authenticated_client: TestClient):
    client_row, agent = _create_client_and_agent(authenticated_client)
    agent_id = agent["id"]

    # Memory CRUD
    mem = authenticated_client.post(
        f"/api/agents/{agent_id}/memories",
        json={"content": "Prefers concise bullet points", "kind": "preference", "contact_identifier": "u_1"},
    )
    assert mem.status_code == 201
    assert len(authenticated_client.get(f"/api/agents/{agent_id}/memories").json()) == 1

    # Knowledge Collection
    col = authenticated_client.post(f"/api/agents/{agent_id}/collections", json={"name": "Pricing Docs"})
    assert col.status_code == 201

    # Marketplace list & install
    tpls = authenticated_client.get("/api/marketplace/templates").json()
    assert len(tpls) >= 1
    installed = authenticated_client.post(
        f"/api/marketplace/templates/{tpls[0]['id']}/install",
        json={"client_id": client_row["id"], "name": "From Template"},
    )
    assert installed.status_code == 201

    # Developer API Key + Public /v1/agents
    key_resp = authenticated_client.post("/api/developer/keys", json={"name": "CI Key"})
    assert key_resp.status_code == 201
    token = key_resp.json()["token"]
    pub = authenticated_client.get("/api/v1/agents", headers={"Authorization": f"Bearer {token}"})
    assert pub.status_code == 200
    assert any(a["id"] == agent_id for a in pub.json())

    # Webhook CRUD
    hook = authenticated_client.post(
        f"/api/developer/agents/{agent_id}/webhooks",
        json={"name": "Test Hook", "url": "https://example.com/hook"},
    )
    assert hook.status_code == 201
