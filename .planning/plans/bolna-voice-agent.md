# Plan: Bolna AI + Sarvam Tanglish Voice Agent Integration

## Codebase Summary (from inspection)

### Existing Voice Agent Architecture
- **Agent kinds**: `chat` | `voice` — fixed at creation, stored in `agents.kind`
- **Voice providers currently**: ElevenLabs (voice/STT/TTS/LLM), Twilio/Telnyx (phone carriers)
- **Provider abstraction**: `CallAccount` model (one per agency+provider), stored encrypted
- **Current PROVIDERS tuple**: `("elevenlabs", "twilio", "telnyx")`
- **Phone lines**: `PhoneChannel` table links a phone number → agent → ElevenLabs
- **Call records**: `PhoneCall` table (one per inbound call, with transcript/duration/cost)
- **Voice agent creation wizard**: `apps/web/app/agents/new/page.tsx` — selects kind=voice, then picks ElevenLabs voice + greeting
- **Voice tab on agent detail**: `apps/web/components/agent-voice-tab.tsx` — currently ElevenLabs voice/greeting only
- **Phone settings**: `apps/web/components/phone-accounts.tsx` — ElevenLabs + carrier credentials in Settings > Phone calls
- **Backend router**: `apps/api/app/routers/phone.py` — accounts, lines, webhooks, tools
- **Backend service**: `apps/api/app/services/phone_calls.py` — ElevenLabs orchestration, inbound callbacks, tool execution
- **Telephony sub-services**: `apps/api/app/services/telephony/elevenlabs.py`, `carriers.py`
- **Knowledge base**: `apps/api/app/services/knowledge.py` — semantic + keyword retrieval from `KnowledgeDocument` table
- **i18n**: `apps/web/lib/i18n/dicts/phone.ts` (en + es)
- **Latest migration**: `0062_contact_whatsapp_blocks.py` — next is `0063`
- **Agent model fields for voice**: `kind`, `voice_id`, `voice_name`, `greeting`, `transfer_number`, `transfer_when`, `voice_model` (via VoiceModelPicker)

### What Bolna Is (from PDF)
- Platform at `platform.bolna.ai` / API at `api.bolna.ai`
- Creates AI voice agents with configurable STT, TTS, LLM
- Tanglish config: STT=Sarvam saaras:v4, TTS=Sarvam Bulbul v3, LLM=OpenAI gpt-4.1-mini
- Phone numbers via Plivo/Vobiz (India +91) or Twilio (US)
- Inbound: turn on inbound calling, assign number to agent
- Outbound: `POST api.bolna.ai/call` with `agent_id`, `recipient_phone_number`, `from_phone_number`
- Campaigns: batch CSV upload
- Knowledge base: upload PDF/URL directly in Bolna dashboard (or use tool callback for retrieval)
- Human transfer: "Transfer Call" tool with pre-tool Tamil message

## Key Design Decisions

1. **Bolna as a parallel provider, not replacing ElevenLabs** — `call_accounts` table already supports multiple providers via unique(agency_id, provider). Add `"bolna"` as a new provider.

2. **BolnaAgent table (new)** — Bolna manages its own agent config in their cloud. We store the Bolna agent ID + our configuration that maps to it. This is analogous to `PhoneChannel.elevenlabs_agent_id`.

3. **PhoneChannel extension for Bolna** — Bolna phone lines use a different provider flow: number is bought on Bolna's platform, we store just the phone number + bolna_agent_id. No SIP routing needed from our side.

4. **Outbound calls table (new)** — Tracks single outbound calls and campaign runs.

5. **Frontend: extend voice tab** — Add a "Voice Provider" selector (ElevenLabs | Bolna) on voice agents. When Bolna is selected, show Bolna-specific configuration panel.

6. **Tanglish preset** — Pre-defined language config in backend constants; selectable in the UI.

---

## Task Breakdown

### TASK 1: DB Migration (0063_bolna_voice_agent.py) ✅ PENDING
**Files to create/modify:**
- `apps/api/migrations/versions/0063_bolna_voice_agent.py` (NEW)
- `apps/api/app/models.py` (ADD BolnaAgent, BolnaCall, OutboundCampaign, CampaignCall models + columns to Agent)

**Changes:**
- Add to `agents` table: `voice_provider` (String 20, default "elevenlabs"), `bolna_agent_id` (String 80, nullable)
- NEW table `bolna_agents`: id, agency_id, agent_id (FK→agents), bolna_agent_id, name, language, stt_provider, tts_provider, llm_provider, llm_model, temperature, max_tokens, welcome_message, transfer_number, inbound_enabled, inbound_phone_number, business_hours_json, call_timeout_seconds, created_at, updated_at
- NEW table `bolna_calls`: id, agency_id, bolna_agent_id (FK→bolna_agents), direction (inbound/outbound), caller_number, customer_name, duration_seconds, status, started_at, ended_at, campaign_id, transfer_occurred, bolna_call_id (external)
- NEW table `bolna_campaigns`: id, agency_id, bolna_agent_id (FK), name, status, csv_filename, total_calls, success_count, fail_count, calling_hours_start, calling_hours_end, created_at, updated_at
- NEW table `bolna_campaign_calls`: id, campaign_id (FK), customer_number, customer_name, call_reason, status, bolna_call_id, started_at, ended_at

### TASK 2: Backend Bolna Service ✅ PENDING
**Files to create:**
- `apps/api/app/services/telephony/bolna.py` (NEW) — Bolna API client
- `apps/api/app/services/bolna_calls.py` (NEW) — Bolna orchestration layer
- `apps/api/app/schemas_bolna.py` (NEW) — Pydantic schemas

**bolna.py API client:**
- `validate_key(api_key)` → `GET api.bolna.ai/v1/agents` to verify key
- `create_agent(api_key, config)` → `POST api.bolna.ai/v1/agent`
- `update_agent(api_key, agent_id, config)` → `PUT api.bolna.ai/v1/agent/{agent_id}`
- `get_agent(api_key, agent_id)` → `GET api.bolna.ai/v1/agent/{agent_id}`
- `make_call(api_key, agent_id, recipient, caller_id)` → `POST api.bolna.ai/call`
- `get_call(api_key, call_id)` → `GET api.bolna.ai/v1/logs/{call_id}`

**bolna_calls.py:**
- `BOLNA_PROVIDER = "bolna"`
- `TANGLISH_PRESET` — STT/TTS/LLM defaults
- `get_bolna_account(db, agency_id)` — fetch+decrypt API key
- `create_or_update_bolna_agent(db, agent, config)` — sync to Bolna cloud
- `start_outbound_call(db, bolna_agent, customer_phone, customer_name, reason)` — call Bolna API
- `run_campaign_batch(db, campaign)` — iterate CSV rows
- `webhook_handler(db, payload)` — process Bolna call status webhooks
- `get_call_history(db, agency_id, filters)` — query bolna_calls

### TASK 3: Backend Router Extension ✅ PENDING
**Files to modify:**
- `apps/api/app/routers/phone.py` (EXTEND — add bolna account endpoints)
- `apps/api/app/main.py` (ADD bolna router)
**Files to create:**
- `apps/api/app/routers/bolna.py` (NEW)

**New endpoints in bolna.py router:**
- `GET /bolna/agents` — list Bolna agents for agency
- `POST /bolna/agents` — create Bolna agent config (creates in Bolna cloud + DB)
- `GET /bolna/agents/{id}` — get Bolna agent
- `PUT /bolna/agents/{id}` — update Bolna agent
- `DELETE /bolna/agents/{id}` — delete
- `POST /bolna/agents/{id}/call` — make single outbound call
- `POST /bolna/campaigns` — create campaign (CSV upload)
- `GET /bolna/campaigns` — list campaigns
- `PUT /bolna/campaigns/{id}/pause` — pause
- `PUT /bolna/campaigns/{id}/resume` — resume
- `GET /bolna/calls` — call history (filterable)
- `POST /public/bolna/webhook` — inbound webhook (rate limited, unauth)

**Extend existing `/phone/accounts` and `CallAccountIn`:**
- Add `"bolna"` to `PROVIDERS` in `phone_calls.py`
- Bolna account: `api_key` field (like elevenlabs)

### TASK 4: Frontend — Phone Accounts Settings (Bolna credentials) ✅ PENDING
**Files to modify:**
- `apps/web/components/phone-accounts.tsx` — add Bolna as a "voice AI" section (alongside ElevenLabs)
- `apps/web/lib/i18n/dicts/phone.ts` — add bolna i18n strings
- `apps/web/types/index.ts` — extend `CallProvider` to include `"bolna"`, add `BolnaAgent`, `BolnaCall`, `BolnaCampaign` types

### TASK 5: Frontend — Voice Agent Creation Wizard ✅ PENDING
**Files to modify:**
- `apps/web/app/agents/new/page.tsx` — add voice provider selection step (ElevenLabs | Bolna) in the `voice` step

**When Bolna selected:**
- Skip ElevenLabs voice picker
- Show language selector: English | Tamil | Tanglish
- Show Bolna agent name, STT/TTS/LLM fields (pre-filled with Tanglish defaults)

### TASK 6: Frontend — Agent Voice Tab (Bolna Config Panels) ✅ PENDING
**Files to create:**
- `apps/web/components/bolna/bolna-agent-config.tsx` — Bolna agent config form
- `apps/web/components/bolna/bolna-inbound.tsx` — inbound call settings
- `apps/web/components/bolna/bolna-outbound.tsx` — single call + campaign UI
- `apps/web/components/bolna/bolna-history.tsx` — call history table

**Files to modify:**
- `apps/web/components/agent-voice-tab.tsx` — render Bolna panels when `agent.voice_provider === "bolna"`
- `apps/web/app/agents/[id]/[[...section]]/page.tsx` — pass voice_provider to voice tab

### TASK 7: Backend Tests ✅ PENDING
**Files to create:**
- `apps/api/tests/test_bolna.py`

**Tests:**
- Bolna account CRUD (mocked)
- Agent creation + sync to Bolna (mocked httpx)
- Outbound call endpoint (mocked)
- Campaign creation
- Webhook handler with valid/invalid payloads
- Call history API
- Tenant isolation (agency A cannot see agency B's agents)
- Knowledge retrieval integration

### TASK 8: Environment + Docs ✅ PENDING
**Files to modify:**
- `apps/api/.env.example` — add BOLNA_API_KEY, SARVAM_API_KEY, PLIVO_AUTH_ID, PLIVO_AUTH_TOKEN, VOBIZ_API_KEY, VOICE_WEBHOOK_SECRET
- `CHANGELOG.md` — add entry for Bolna integration

---

## Execution Order
1. TASK 1 (migration + models) — foundation for everything
2. TASK 2 (Bolna service) — backend logic
3. TASK 3 (router) — API endpoints
4. TASK 4 (phone-accounts UI) — credentials
5. TASK 5 (wizard) — creation flow
6. TASK 6 (voice tab + Bolna panels) — main UI
7. TASK 7 (tests) — verification
8. TASK 8 (env + docs) — wrap-up
