"""Bolna AI voice agent integration.

Adds voice_provider column to agents, and creates the bolna_agents,
bolna_calls, bolna_campaigns and bolna_campaign_calls tables.

Fully additive — no existing columns are changed, nothing is dropped.
"""
from alembic import op
import sqlalchemy as sa

revision = "0063_bolna_voice_agent"
down_revision = "0062_contact_whatsapp_blocks"
branch_labels = None
depends_on = None


def upgrade():
    # Add voice_provider to agents (default "elevenlabs" for all existing rows).
    op.add_column(
        "agents",
        sa.Column("voice_provider", sa.String(20), nullable=False, server_default="elevenlabs"),
    )

    # Bolna agents — one per Reno AI voice agent that uses Bolna as its provider.
    op.create_table(
        "bolna_agents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bolna_agent_id", sa.String(80), nullable=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("language", sa.String(20), nullable=False, server_default="tanglish"),
        sa.Column("stt_provider", sa.String(80), nullable=False, server_default="sarvam"),
        sa.Column("stt_model", sa.String(80), nullable=False, server_default="saaras:v4"),
        sa.Column("tts_provider", sa.String(80), nullable=False, server_default="sarvam"),
        sa.Column("tts_model", sa.String(80), nullable=False, server_default="bulbul:v3"),
        sa.Column("tts_voice", sa.String(80), nullable=False, server_default=""),
        sa.Column("llm_provider", sa.String(80), nullable=False, server_default="openai"),
        sa.Column("llm_model", sa.String(180), nullable=False, server_default="gpt-4.1-mini"),
        sa.Column("temperature", sa.Float(), nullable=False, server_default="0.3"),
        sa.Column("max_tokens", sa.Integer(), nullable=False, server_default="400"),
        sa.Column("welcome_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("inbound_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("inbound_phone_number", sa.String(32), nullable=True),
        sa.Column("business_hours", sa.JSON(), nullable=True),
        sa.Column("call_timeout_seconds", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("transfer_number", sa.String(32), nullable=True),
        sa.Column(
            "transfer_message",
            sa.Text(),
            nullable=False,
            server_default="Oru nimisham, ungala namma team kitta connect panren.",
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("agent_id", name="uq_bolna_agents_agent_id"),
    )
    op.create_index("ix_bolna_agents_agency_id", "bolna_agents", ["agency_id"])
    op.create_index("ix_bolna_agents_agent_id", "bolna_agents", ["agent_id"])

    # Bolna campaigns — outbound calling batches.
    op.create_table(
        "bolna_campaigns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bolna_agent_db_id", sa.Uuid(), sa.ForeignKey("bolna_agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("total_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fail_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("calling_hours_start", sa.String(5), nullable=True),
        sa.Column("calling_hours_end", sa.String(5), nullable=True),
        sa.Column("from_phone_number", sa.String(32), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_bolna_campaigns_agency_id", "bolna_campaigns", ["agency_id"])
    op.create_index("ix_bolna_campaigns_bolna_agent_db_id", "bolna_campaigns", ["bolna_agent_db_id"])

    # Bolna calls — one record per inbound or outbound call.
    op.create_table(
        "bolna_calls",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bolna_agent_db_id", sa.Uuid(), sa.ForeignKey("bolna_agents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("bolna_call_id", sa.String(120), nullable=True),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("caller_number", sa.String(32), nullable=True),
        sa.Column("customer_name", sa.String(180), nullable=True),
        sa.Column("call_reason", sa.String(300), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="initiated"),
        sa.Column("transfer_occurred", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("campaign_id", sa.Uuid(), sa.ForeignKey("bolna_campaigns.id", ondelete="SET NULL"), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_bolna_calls_agency_id", "bolna_calls", ["agency_id"])
    op.create_index("ix_bolna_calls_bolna_agent_db_id", "bolna_calls", ["bolna_agent_db_id"])
    op.create_index("ix_bolna_calls_campaign_id", "bolna_calls", ["campaign_id"])
    op.create_index("ix_bolna_calls_bolna_call_id", "bolna_calls", ["bolna_call_id"])

    # Campaign call rows — one per CSV row.
    op.create_table(
        "bolna_campaign_calls",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("campaign_id", sa.Uuid(), sa.ForeignKey("bolna_campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_number", sa.String(32), nullable=False),
        sa.Column("customer_name", sa.String(180), nullable=True),
        sa.Column("call_reason", sa.String(300), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("bolna_call_id", sa.String(120), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_bolna_campaign_calls_campaign_id", "bolna_campaign_calls", ["campaign_id"])


def downgrade():
    op.drop_index("ix_bolna_campaign_calls_campaign_id", table_name="bolna_campaign_calls")
    op.drop_table("bolna_campaign_calls")
    op.drop_index("ix_bolna_calls_bolna_call_id", table_name="bolna_calls")
    op.drop_index("ix_bolna_calls_campaign_id", table_name="bolna_calls")
    op.drop_index("ix_bolna_calls_bolna_agent_db_id", table_name="bolna_calls")
    op.drop_index("ix_bolna_calls_agency_id", table_name="bolna_calls")
    op.drop_table("bolna_calls")
    op.drop_index("ix_bolna_campaigns_bolna_agent_db_id", table_name="bolna_campaigns")
    op.drop_index("ix_bolna_campaigns_agency_id", table_name="bolna_campaigns")
    op.drop_table("bolna_campaigns")
    op.drop_index("ix_bolna_agents_agent_id", table_name="bolna_agents")
    op.drop_index("ix_bolna_agents_agency_id", table_name="bolna_agents")
    op.drop_table("bolna_agents")
    op.drop_column("agents", "voice_provider")
