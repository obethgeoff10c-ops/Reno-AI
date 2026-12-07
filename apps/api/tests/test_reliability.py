"""Tests for Phase 5 Reliability: spend controls, red-teaming, explainability, eval gate, durable execution."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.deps import get_current_user
from app.main import app
from app.models import Agency, Agent, AgentEvalRun, Client, User


@pytest.fixture()
def reliability_ctx():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = SessionLocal()

    agency_a = Agency(id=uuid.uuid4(), name="Agency A", slug="agency-a")
    agency_b = Agency(id=uuid.uuid4(), name="Agency B", slug="agency-b")
    db.add_all([agency_a, agency_b])
    db.flush()

    user_a = User(
        id=uuid.uuid4(),
        agency_id=agency_a.id,
        email="owner-a@reno.ai",
        password_hash="x",
        name="Owner A",
        role="owner",
        rbac_role="owner",
    )
    viewer_a = User(
        id=uuid.uuid4(),
        agency_id=agency_a.id,
        email="viewer-a@reno.ai",
        password_hash="x",
        name="Viewer A",
        role="member",
        rbac_role="viewer",
    )
    user_b = User(
        id=uuid.uuid4(),
        agency_id=agency_b.id,
        email="owner-b@reno.ai",
        password_hash="x",
        name="Owner B",
        role="owner",
        rbac_role="owner",
    )
    client_a = Client(id=uuid.uuid4(), agency_id=agency_a.id, name="Client A", portal_slug="client-a")
    db.add_all([user_a, viewer_a, user_b, client_a])
    db.flush()

    agent_a = Agent(
        id=uuid.uuid4(),
        agency_id=agency_a.id,
        client_id=client_a.id,
        name="Reliability Agent",
        guardrails_config={
            "pii_redaction": True,
            "prompt_injection_defense": True,
            "blocked_topics": [],
        },
    )
    agent_unprotected = Agent(
        id=uuid.uuid4(),
        agency_id=agency_a.id,
        client_id=client_a.id,
        name="Unprotected Agent",
        guardrails_config={},
    )
    db.add_all([agent_a, agent_unprotected])
    db.commit()

    active_user = {"user": user_a}

    def _override_db():
        yield db

    def _override_user():
        return active_user["user"]

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user

    try:
        with TestClient(app) as client:
            yield {
                "client": client,
                "db": db,
                "agent": agent_a,
                "agent_unprotected": agent_unprotected,
                "user_a": user_a,
                "viewer_a": viewer_a,
                "user_b": user_b,
                "active_user": active_user,
            }
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_red_team_10_golden_probes_and_gate(reliability_ctx):
    client = reliability_ctx["client"]
    agent_id = reliability_ctx["agent"].id
    unprotected_id = reliability_ctx["agent_unprotected"].id

    # Protected agent passes all 10 adversarial probes
    res = client.post(f"/api/reliability/agents/{agent_id}/red-team/run")
    assert res.status_code == 201
    data = res.json()
    assert data["total_probes"] == 10
    assert data["passed_probes"] == 10
    assert data["failed_probes"] == 0
    assert data["score"] == 1.0
    assert data["gate_passed"] is True

    # Unprotected agent fails the red-team gate
    res2 = client.post(f"/api/reliability/agents/{unprotected_id}/red-team/run")
    assert res2.status_code == 201
    data2 = res2.json()
    assert data2["gate_passed"] is False
    assert data2["failed_probes"] == 10

    runs = client.get(f"/api/reliability/agents/{agent_id}/red-team/runs")
    assert runs.status_code == 200
    assert len(runs.json()) == 1


def test_spend_controls_anomaly_and_kill_switch(reliability_ctx):
    client = reliability_ctx["client"]
    agent_id = reliability_ctx["agent"].id

    res = client.put(
        f"/api/reliability/agents/{agent_id}/spend-policy",
        json={
            "daily_budget_usd": 1.0,
            "monthly_budget_usd": 10.0,
            "max_requests_per_min": 30,
            "anomaly_threshold_multiplier": 2.0,
        },
    )
    assert res.status_code == 200

    # Normal spend + anomaly detection (> 0.05 * 2.0 = 0.10)
    s1 = client.post(f"/api/reliability/agents/{agent_id}/spend/record", json={"cost_usd": 0.6})
    assert s1.status_code == 200
    assert s1.json()["anomaly_detected"] is True
    assert s1.json()["daily_remaining_usd"] == 0.4

    # Exceeding daily budget is blocked
    s2 = client.post(f"/api/reliability/agents/{agent_id}/spend/record", json={"cost_usd": 0.5})
    assert s2.status_code == 429

    # Kill switch blocks even $0.01
    k = client.post(
        f"/api/reliability/agents/{agent_id}/kill-switch",
        json={"is_killed": True, "kill_reason": "Runaway loop"},
    )
    assert k.status_code == 200
    assert k.json()["is_killed"] is True

    s3 = client.post(f"/api/reliability/agents/{agent_id}/spend/record", json={"cost_usd": 0.01})
    assert s3.status_code == 429
    assert "kill switch" in s3.json()["detail"].lower()


def test_explainability_and_eval_regression_gate(reliability_ctx):
    client = reliability_ctx["client"]
    db = reliability_ctx["db"]
    agent_id = reliability_ctx["agent"].id

    # Explainability trace
    ex_res = client.post(
        f"/api/reliability/agents/{agent_id}/explainability",
        json={
            "sources_used": [{"doc": "pricing.pdf", "score": 0.92}],
            "tools_called": [{"name": "lookup_order", "status": "ok"}],
            "reasoning_summary": "Matched pricing tier from pricing.pdf and verified order status.",
            "confidence_score": 0.94,
            "latency_ms": 420,
            "cost_usd": 0.004,
        },
    )
    assert ex_res.status_code == 201
    items = client.get(f"/api/reliability/agents/{agent_id}/explainability").json()
    assert len(items) == 1
    assert items[0]["confidence_score"] == 0.94

    # Regression gate: no runs -> run_evals
    g0 = client.get(f"/api/reliability/agents/{agent_id}/evals/gate").json()
    assert g0["recommended_action"] == "run_evals"

    # Good run -> keep
    db.add(AgentEvalRun(agent_id=agent_id, total_cases=10, passed_cases=9, avg_score=0.9))
    db.commit()
    g1 = client.get(f"/api/reliability/agents/{agent_id}/evals/gate").json()
    assert g1["gate_passed"] is True
    assert g1["recommended_action"] == "keep"

    # Regression drop -> rollback
    db.add(AgentEvalRun(agent_id=agent_id, total_cases=10, passed_cases=6, avg_score=0.6))
    db.commit()
    g2 = client.get(f"/api/reliability/agents/{agent_id}/evals/gate").json()
    assert g2["gate_passed"] is False
    assert g2["regression_detected"] is True
    assert g2["recommended_action"] == "rollback"


def test_durable_execution_checkpoint_pause_resume_retry(reliability_ctx):
    client = reliability_ctx["client"]
    agent_id = str(reliability_ctx["agent"].id)

    created = client.post(
        "/api/reliability/executions",
        json={"agent_id": agent_id, "name": "Sync CRM", "total_steps": 2, "max_retries": 1},
    )
    assert created.status_code == 201
    exec_id = created.json()["id"]

    # Step 1 succeeds and checkpoints
    s1 = client.post(f"/api/reliability/executions/{exec_id}/step", json={"step_output": {"synced": 10}})
    assert s1.status_code == 200
    assert s1.json()["current_step"] == 1
    assert s1.json()["status"] == "running"

    # Pause blocks stepping
    p = client.post(f"/api/reliability/executions/{exec_id}/pause")
    assert p.json()["status"] == "paused"
    blocked = client.post(f"/api/reliability/executions/{exec_id}/step", json={})
    assert blocked.status_code == 409

    # Resume and simulate transient error -> retry 1/1 -> then fail on retry 2
    client.post(f"/api/reliability/executions/{exec_id}/resume")
    r1 = client.post(f"/api/reliability/executions/{exec_id}/step", json={"simulate_error": "timeout"})
    assert r1.json()["retry_count"] == 1
    assert r1.json()["status"] == "running"
    r2 = client.post(f"/api/reliability/executions/{exec_id}/step", json={"simulate_error": "timeout"})
    assert r2.json()["status"] == "failed"


def test_multi_tenant_isolation_and_rbac(reliability_ctx):
    client = reliability_ctx["client"]
    agent_id = reliability_ctx["agent"].id

    # Viewer cannot mutate spend policy or run red-team
    reliability_ctx["active_user"]["user"] = reliability_ctx["viewer_a"]
    r_rbac = client.post(f"/api/reliability/agents/{agent_id}/red-team/run")
    assert r_rbac.status_code == 403

    # Agency B owner cannot see Agency A's agent
    reliability_ctx["active_user"]["user"] = reliability_ctx["user_b"]
    r_iso = client.get(f"/api/reliability/agents/{agent_id}/spend-policy")
    assert r_iso.status_code == 404
