"""Add Phase 8 Intelligence tables: conversation_insights, knowledge_gaps, agent_simulations, cost_policies, and freshness columns."""

from alembic import op
import sqlalchemy as sa

revision = "0072_phase8_intelligence"
down_revision = "0071_phase7_agency_monetization"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "knowledge_documents",
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("content_hash", sa.String(64), nullable=True),
    )

    op.create_table(
        "conversation_insights",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("conversation_id", sa.Uuid(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("intent", sa.String(80), nullable=False, server_default="general", index=True),
        sa.Column("topics", sa.JSON(), nullable=False),
        sa.Column("sentiment", sa.String(20), nullable=False, server_default="neutral", index=True),
        sa.Column("sentiment_score", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("qa_score", sa.Float(), nullable=False, server_default="80"),
        sa.Column("auto_tags", sa.JSON(), nullable=False),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "knowledge_gaps",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("conversation_id", sa.Uuid(), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("sources_searched", sa.JSON(), nullable=False),
        sa.Column("suggested_question", sa.Text(), nullable=False, server_default=""),
        sa.Column("suggested_answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("cluster_label", sa.String(120), nullable=False, server_default="general"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open", index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "agent_simulations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("persona", sa.String(40), nullable=False, server_default="friendly"),
        sa.Column("turns", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("variant_a_prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("variant_b_prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("variant_a_model", sa.String(180), nullable=False, server_default=""),
        sa.Column("variant_b_model", sa.String(180), nullable=False, server_default=""),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("winner", sa.String(10), nullable=False, server_default="tie"),
        sa.Column("created_by", sa.String(255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "cost_policies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("daily_budget_usd", sa.Float(), nullable=False, server_default="10"),
        sa.Column("monthly_budget_usd", sa.Float(), nullable=False, server_default="100"),
        sa.Column("fallback_model", sa.String(180), nullable=False, server_default=""),
        sa.Column("max_response_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("alert_threshold_pct", sa.Integer(), nullable=False, server_default="80"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("cost_policies")
    op.drop_table("agent_simulations")
    op.drop_table("knowledge_gaps")
    op.drop_table("conversation_insights")
    op.drop_column("knowledge_documents", "content_hash")
    op.drop_column("knowledge_documents", "last_synced_at")
