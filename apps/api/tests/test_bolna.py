"""Tests for Bolna AI + Sarvam Tanglish voice agent integration.

All external Bolna HTTP calls are mocked — no real phone calls are made.
"""

import io
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from app.services import bolna_calls


def _register_and_login(client, email="owner@reno.com", password="Password123!", agency_name="Reno Agency"):
    res = client.post(
        "/api/auth/register",
        json={"agency_name": agency_name, "name": "Owner", "email": email, "password": password},
    )
    assert res.status_code == 201, res.text
    return client


def _setup_client_and_voice_agent(client, voice_provider="bolna", model="gpt-4.1-mini"):
    c = client.post("/api/clients", json={"name": "TrendKart"}).json()
    a = client.post(
        "/api/agents",
        json={
            "client_id": c["id"],
            "name": "Priya Support",
            "kind": "voice",
            "voice_provider": voice_provider,
            "model": model,
            "greeting": "Vanakkam! TrendKart support.",
        },
    )
    assert a.status_code == 201, a.text
    return c, a.json()


def test_bolna_account_crud_and_secret_redaction(client, monkeypatch):
    _register_and_login(client)
    monkeypatch.setattr("app.routers.bolna.validate_key", AsyncMock(return_value="Bolna API key is valid."))

    # Initially unconfigured
    res = client.get("/api/bolna/account")
    assert res.status_code == 200
    assert res.json()["configured"] is False

    # Validate
    val = client.post("/api/bolna/account/validate", json={"api_key": "bn-secret-123456"})
    assert val.status_code == 200
    assert val.json()["ok"] is True

    # Save
    put = client.put("/api/bolna/account", json={"api_key": "bn-secret-123456"})
    assert put.status_code == 200
    data = put.json()
    assert data["configured"] is True
    assert data["secret_hint"] == "…3456"
    assert "bn-secret-123456" not in str(data)

    # Delete
    dele = client.delete("/api/bolna/account")
    assert dele.status_code == 204
    assert client.get("/api/bolna/account").json()["configured"] is False


def test_existing_elevenlabs_voice_agent_still_works(client):
    _register_and_login(client)
    _, agent = _setup_client_and_voice_agent(client, voice_provider="elevenlabs", model="eleven_realtime_v1_mini")
    assert agent["kind"] == "voice"
    assert agent["voice_provider"] == "elevenlabs"


def test_bolna_agent_create_update_and_tanglish_defaults(client, monkeypatch):
    _register_and_login(client)
    monkeypatch.setattr("app.routers.bolna.validate_key", AsyncMock(return_value="ok"))
    monkeypatch.setattr("app.services.bolna_calls.create_agent", AsyncMock(return_value={"agent_id": "bolna-ext-1"}))
    monkeypatch.setattr("app.services.bolna_calls.update_agent", AsyncMock(return_value={"agent_id": "bolna-ext-1"}))

    client.put("/api/bolna/account", json={"api_key": "bn-key-9999"})
    _, agent = _setup_client_and_voice_agent(client, voice_provider="bolna")

    create_res = client.post(
        f"/api/bolna/agents/{agent['id']}",
        json={
            "name": "Priya Tanglish",
            "language": "tanglish",
            "welcome_message": "Vanakkam! Eppadi help pannalam?",
            "transfer_number": "+919876543210",
        },
    )
    assert create_res.status_code == 200, create_res.text
    ba = create_res.json()
    assert ba["bolna_agent_id"] == "bolna-ext-1"
    assert ba["stt_provider"] == "sarvam"
    assert ba["stt_model"] == "saaras:v4"
    assert ba["tts_provider"] == "sarvam"
    assert ba["tts_model"] == "bulbul:v3"
    assert ba["llm_provider"] == "openai"
    assert ba["llm_model"] == "gpt-4.1-mini"
    assert ba["transfer_number"] == "+919876543210"

    # Update inbound settings
    upd_res = client.put(
        f"/api/bolna/agents/{agent['id']}",
        json={"inbound_enabled": True, "inbound_phone_number": "+919800000001", "call_timeout_seconds": 240},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["inbound_enabled"] is True
    assert upd_res.json()["inbound_phone_number"] == "+919800000001"
    assert upd_res.json()["call_timeout_seconds"] == 240


def test_outbound_call_and_duplicate_prevention(client, monkeypatch):
    _register_and_login(client)
    monkeypatch.setattr("app.routers.bolna.validate_key", AsyncMock(return_value="ok"))
    monkeypatch.setattr("app.services.bolna_calls.create_agent", AsyncMock(return_value={"agent_id": "bolna-ext-2"}))
    monkeypatch.setattr("app.services.bolna_calls.make_call", AsyncMock(return_value={"call_id": "call-abc-1"}))

    client.put("/api/bolna/account", json={"api_key": "bn-key-9999"})
    _, agent = _setup_client_and_voice_agent(client, voice_provider="bolna")
    client.post(f"/api/bolna/agents/{agent['id']}", json={"name": "Outbound Agent", "language": "tanglish"})

    res = client.post(
        f"/api/bolna/agents/{agent['id']}/call",
        json={
            "customer_number": "+919876543210",
            "from_number": "+919800000001",
            "customer_name": "Karthik",
            "call_reason": "Order confirmation",
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["bolna_call_id"] == "call-abc-1"
    assert res.json()["direction"] == "outbound"

    # Immediate duplicate call to same number is blocked
    dup = client.post(
        f"/api/bolna/agents/{agent['id']}/call",
        json={
            "customer_number": "+919876543210",
            "from_number": "+919800000001",
        },
    )
    assert dup.status_code == 400


def test_campaign_csv_dedup_pause_resume_and_calling_hours(client, monkeypatch):
    _register_and_login(client)
    monkeypatch.setattr("app.routers.bolna.validate_key", AsyncMock(return_value="ok"))
    monkeypatch.setattr("app.services.bolna_calls.create_agent", AsyncMock(return_value={"agent_id": "bolna-ext-3"}))
    monkeypatch.setattr("app.services.bolna_calls.run_campaign_bg", AsyncMock())

    client.put("/api/bolna/account", json={"api_key": "bn-key-9999"})
    _, agent = _setup_client_and_voice_agent(client, voice_provider="bolna")
    client.post(f"/api/bolna/agents/{agent['id']}", json={"name": "Campaign Agent", "language": "tanglish"})

    csv_body = (
        "contact_number,customer_name,call_reason\n"
        "+919812345678,Divya,refund processed\n"
        "+919812345678,Divya,duplicate\n"
        "+919900112233,Arun,delivery reschedule\n"
    )
    res = client.post(
        f"/api/bolna/agents/{agent['id']}/campaigns",
        data={"name": "COD Batch", "from_phone_number": "+919800000001", "calling_hours_start": "09:00", "calling_hours_end": "20:00"},
        files={"csv_file": ("batch.csv", io.BytesIO(csv_body.encode()), "text/csv")},
    )
    assert res.status_code == 200, res.text
    camp = res.json()
    assert camp["total_calls"] == 2  # duplicate skipped

    # Pause & resume
    paused = client.put(f"/api/bolna/campaigns/{camp['id']}/pause")
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    resumed = client.put(f"/api/bolna/campaigns/{camp['id']}/resume")
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "pending"

    # Calling hours helper check
    assert bolna_calls.within_calling_hours("09:00", "20:00", datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)) is True
    assert bolna_calls.within_calling_hours("09:00", "20:00", datetime(2026, 1, 1, 22, 0, tzinfo=timezone.utc)) is False


def test_webhook_inbound_and_secret_and_history(client, monkeypatch):
    _register_and_login(client)
    monkeypatch.setattr("app.routers.bolna.validate_key", AsyncMock(return_value="ok"))
    monkeypatch.setattr("app.services.bolna_calls.create_agent", AsyncMock(return_value={"agent_id": "bolna-inbound-1"}))

    client.put("/api/bolna/account", json={"api_key": "bn-key-9999"})
    _, agent = _setup_client_and_voice_agent(client, voice_provider="bolna")
    client.post(f"/api/bolna/agents/{agent['id']}", json={"name": "Inbound Agent", "language": "tanglish"})

    # Webhook secret enforcement when VOICE_WEBHOOK_SECRET is set
    monkeypatch.setenv("VOICE_WEBHOOK_SECRET", "top-secret-hook")
    bad = client.post("/api/public/bolna/webhook", json={"call_id": "c-1", "status": "completed"})
    assert bad.status_code == 401

    good = client.post(
        "/api/public/bolna/webhook",
        headers={"X-Webhook-Secret": "top-secret-hook"},
        json={
            "call_id": "in-call-1",
            "agent_id": "bolna-inbound-1",
            "direction": "inbound",
            "caller_number": "+919876500000",
            "status": "completed",
            "duration": 95,
            "transfer_occurred": True,
        },
    )
    assert good.status_code == 200
    assert good.json()["ok"] is True

    calls = client.get(f"/api/bolna/calls?agent_id={agent['id']}").json()
    assert len(calls) == 1
    assert calls[0]["direction"] == "inbound"
    assert calls[0]["duration_seconds"] == 95
    assert calls[0]["transfer_occurred"] is True


def test_knowledge_tool_endpoint(client, monkeypatch):
    _register_and_login(client)
    monkeypatch.setattr("app.routers.bolna.validate_key", AsyncMock(return_value="ok"))
    monkeypatch.setattr("app.services.bolna_calls.create_agent", AsyncMock(return_value={"agent_id": "bolna-kb-1"}))
    monkeypatch.setattr("app.services.bolna_calls.retrieve_knowledge", lambda db, agent, q: ["Return window is 7 days."])

    client.put("/api/bolna/account", json={"api_key": "bn-key-9999"})
    _, agent = _setup_client_and_voice_agent(client, voice_provider="bolna")
    client.post(f"/api/bolna/agents/{agent['id']}", json={"name": "KB Agent", "language": "tanglish"})

    res = client.post(f"/api/public/bolna/agents/{agent['id']}/knowledge", json={"query": "return policy"})
    assert res.status_code == 200
    assert "7 days" in res.json()["result"]


def test_unsynced_agent_autosyncs_on_call_and_uses_vobiz_v2_payload(client, monkeypatch):
    _register_and_login(client)
    monkeypatch.setattr("app.routers.bolna.validate_key", AsyncMock(return_value="ok"))

    captured_payloads = []

    async def fake_create(api_key, config):
        from app.services.telephony.bolna import _agent_payload
        captured_payloads.append(_agent_payload(config))
        return {"agent_id": "bolna-v2-vobiz-1"}

    monkeypatch.setattr("app.services.bolna_calls.create_agent", fake_create)
    monkeypatch.setattr("app.services.bolna_calls.make_call", AsyncMock(return_value={"call_id": "call-vobiz-1"}))

    _, agent = _setup_client_and_voice_agent(client, voice_provider="bolna")

    # Create Bolna config BEFORE saving Bolna API key -> saved locally with last_error, bolna_agent_id=None
    ba_res = client.post(
        f"/api/bolna/agents/{agent['id']}",
        json={"name": "Yazhini", "language": "tanglish", "telephony_provider": "vobiz"},
    )
    assert ba_res.status_code == 200
    assert ba_res.json()["bolna_agent_id"] is None
    assert "not configured" in (ba_res.json()["last_error"] or "").lower()

    # Outbound call without API key gives clear root-cause error
    fail_call = client.post(
        f"/api/bolna/agents/{agent['id']}/call",
        json={"customer_number": "+919876543210", "from_number": "+918000000001"},
    )
    assert fail_call.status_code == 400
    assert "api key" in fail_call.json()["detail"].lower()

    # Now save Bolna API key and place the call -> auto-syncs first, then calls!
    client.put("/api/bolna/account", json={"api_key": "bn-key-vobiz"})
    ok_call = client.post(
        f"/api/bolna/agents/{agent['id']}/call",
        json={"customer_number": "+919876543210", "from_number": "+918000000001"},
    )
    assert ok_call.status_code == 200, ok_call.text
    assert ok_call.json()["bolna_call_id"] == "call-vobiz-1"

    # Verify v2 payload had Vobiz as input/output telephony provider
    assert len(captured_payloads) == 1
    tools_cfg = captured_payloads[0]["agent_config"]["tasks"][0]["tools_config"]
    assert tools_cfg["input"]["provider"] == "vobiz"
    assert tools_cfg["output"]["provider"] == "vobiz"
    assert tools_cfg["synthesizer"]["provider_config"]["language"] == "ta"

    # Verify bolna_agent_id is now persisted
    ba_after = client.get(f"/api/bolna/agents/{agent['id']}").json()
    assert ba_after["bolna_agent_id"] == "bolna-v2-vobiz-1"
    assert ba_after["telephony_provider"] == "vobiz"
