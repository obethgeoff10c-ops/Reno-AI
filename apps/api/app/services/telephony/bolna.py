"""Bolna AI platform API client (v2).

Wraps the official Bolna REST API (https://api.bolna.ai) for Reno AI.
All methods are async and raise BolnaError on failure. API key validation
happens before any secret is stored.

Official endpoints (docs.bolna.ai):
  GET    /v2/agent/all          — list agents (used to validate API key)
  POST   /v2/agent              — create agent (returns agent_id)
  GET    /v2/agent/{agent_id}   — retrieve agent
  PUT    /v2/agent/{agent_id}   — update agent
  DELETE /v2/agent/{agent_id}   — delete agent
  POST   /call                  — initiate outbound call
  GET    /v2/executions/{id}    — call execution / logs
"""

import logging

import httpx

log = logging.getLogger(__name__)

API_BASE = "https://api.bolna.ai"
TIMEOUT = 30
TELEPHONY_PROVIDERS = ("vobiz", "plivo", "twilio")


class BolnaError(Exception):
    """Bolna API returned an error or could not be reached."""


def _headers(api_key: str) -> dict:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


def _detail(response: httpx.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict):
            return str(body.get("detail") or body.get("message") or body.get("error") or body)[:300]
        return str(body)[:300]
    except Exception:
        return response.text[:300]


async def _request(api_key: str, method: str, path: str, **kwargs) -> dict | list:
    url = f"{API_BASE}{path}"
    async with httpx.AsyncClient(timeout=TIMEOUT, headers=_headers(api_key)) as client:
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise BolnaError(f"Bolna could not be reached: {exc.__class__.__name__}") from exc
    if response.status_code == 401:
        raise BolnaError("Bolna rejected the API key. Check it at platform.bolna.ai → Developers → API Keys.")
    if response.status_code == 404:
        raise BolnaError(f"Bolna resource not found ({path}): {_detail(response)}")
    if response.status_code >= 400:
        raise BolnaError(f"Bolna refused the request ({response.status_code}): {_detail(response)}")
    return response.json() if response.content else {}


# ---------------------------------------------------------------------------
# Key validation
# ---------------------------------------------------------------------------

async def validate_key(api_key: str) -> str:
    """Confirm the API key works by listing agents via v2 API."""
    await _request(api_key, "GET", "/v2/agent/all")
    return "Bolna API key is valid."


# ---------------------------------------------------------------------------
# Agent CRUD (v2)
# ---------------------------------------------------------------------------

def _agent_payload(config: dict) -> dict:
    """Build the official Bolna v2 agent creation/update payload."""
    language = config.get("language", "tanglish")
    lang_code = {"tanglish": "ta", "ta": "ta", "en": "en"}.get(language, "ta")

    telephony = (config.get("telephony_provider") or "vobiz").lower()
    if telephony not in TELEPHONY_PROVIDERS:
        telephony = "vobiz"

    synthesizer_provider = config.get("tts_provider", "sarvam")
    synthesizer_model = config.get("tts_model", "bulbul:v3")
    synthesizer_voice = config.get("tts_voice", "") or None

    synth_provider_config: dict = {"language": lang_code}
    if synthesizer_model:
        synth_provider_config["model"] = synthesizer_model
    if synthesizer_voice:
        synth_provider_config["voice"] = synthesizer_voice
        synth_provider_config["voice_id"] = synthesizer_voice

    tools_config: dict = {
        "input": {"provider": telephony, "format": "wav"},
        "output": {"provider": telephony, "format": "wav"},
        "transcriber": {
            "provider": config.get("stt_provider", "sarvam"),
            "model": config.get("stt_model", "saaras:v4"),
            "language": lang_code,
            "stream": True,
        },
        "llm_agent": {
            "agent_type": "simple_llm_agent",
            "agent_flow_type": "streaming",
            "llm_config": {
                "provider": config.get("llm_provider", "openai"),
                "model": config.get("llm_model", "gpt-4.1-mini"),
                "temperature": config.get("temperature", 0.3),
                "max_tokens": config.get("max_tokens", 400),
            },
        },
        "synthesizer": {
            "provider": synthesizer_provider,
            "stream": True,
            "audio_format": "wav",
            "provider_config": synth_provider_config,
        },
    }

    # Human transfer tool — add if a transfer number is configured.
    transfer_number = config.get("transfer_number")
    if transfer_number:
        tools_config["transfer_call"] = {
            "enabled": True,
            "transfer_number": transfer_number,
            "pre_transfer_message": config.get(
                "transfer_message",
                "Oru nimisham, ungala namma team kitta connect panren.",
            ),
        }

    agent_config: dict = {
        "agent_name": config["name"],
        "agent_welcome_message": config.get("welcome_message", "") or "Vanakkam! How can I help you?",
        "agent_type": "other",
        "tasks": [
            {
                "task_type": "conversation",
                "toolchain": {
                    "execution": "sequential",
                    "pipelines": [["transcriber", "llm", "synthesizer"]],
                },
                "tools_config": tools_config,
                "task_config": {
                    "hangup_after_silence": 10,
                    "call_terminate": config.get("call_timeout_seconds", 300),
                },
            }
        ],
    }

    if config.get("webhook_url"):
        agent_config["webhook_url"] = config["webhook_url"]

    return {
        "agent_config": agent_config,
        "agent_prompts": {
            "task_1": {
                "system_prompt": config.get("system_prompt", ""),
            }
        },
    }


async def create_agent(api_key: str, config: dict) -> dict:
    """Create an agent in Bolna cloud via POST /v2/agent."""
    payload = _agent_payload(config)
    result = await _request(api_key, "POST", "/v2/agent", json=payload)
    return result if isinstance(result, dict) else {}


async def update_agent(api_key: str, bolna_agent_id: str, config: dict) -> dict:
    """Update an existing Bolna agent via PUT /v2/agent/{agent_id}."""
    payload = _agent_payload(config)
    result = await _request(api_key, "PUT", f"/v2/agent/{bolna_agent_id}", json=payload)
    return result if isinstance(result, dict) else {}


async def get_agent(api_key: str, bolna_agent_id: str) -> dict:
    """Retrieve a Bolna agent by its ID via GET /v2/agent/{agent_id}."""
    result = await _request(api_key, "GET", f"/v2/agent/{bolna_agent_id}")
    return result if isinstance(result, dict) else {}


async def delete_agent(api_key: str, bolna_agent_id: str) -> None:
    """Delete a Bolna agent via DELETE /v2/agent/{agent_id}. Idempotent."""
    try:
        await _request(api_key, "DELETE", f"/v2/agent/{bolna_agent_id}")
    except BolnaError as exc:
        if "not found" in str(exc).lower():
            return
        raise


# ---------------------------------------------------------------------------
# Outbound calls
# ---------------------------------------------------------------------------

async def make_call(
    api_key: str,
    bolna_agent_id: str,
    recipient_phone: str,
    from_phone: str,
) -> dict:
    """Initiate a single outbound call via Bolna POST /call."""
    if not bolna_agent_id or not bolna_agent_id.strip():
        raise BolnaError("Bolna agent_id is missing.")
    payload: dict = {
        "agent_id": bolna_agent_id.strip(),
        "recipient_phone_number": recipient_phone.strip(),
    }
    if from_phone and from_phone.strip():
        payload["from_phone_number"] = from_phone.strip()
    result = await _request(api_key, "POST", "/call", json=payload)
    return result if isinstance(result, dict) else {}


# ---------------------------------------------------------------------------
# Call logs / history
# ---------------------------------------------------------------------------

async def get_call_logs(api_key: str, bolna_agent_id: str, page: int = 1, page_size: int = 50) -> dict | list:
    """Fetch execution logs for a Bolna agent."""
    return await _request(
        api_key,
        "GET",
        f"/v2/agent/{bolna_agent_id}/executions",
        params={"page_number": page, "page_size": page_size},
    )
