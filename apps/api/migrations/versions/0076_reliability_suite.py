"""Add Phase 5 Reliability tables: spend policies, red-team runs, explainability, durable executions."""

from alembic import op
import sqlalchemy as sa

revision = "0076_reliability_suite"
down_revision = "0075_autonomous_predictive"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_spend_policies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("daily_budget_usd", sa.Float(), nullable=False, server_default="25"),
        sa.Column("monthly_budget_usd", sa.Float(), nullable=False, server_default="250"),
        sa.Column("max_requests_per_min", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("spent_today_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("spent_month_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("anomaly_threshold_multiplier", sa.Float(), nullable=False, server_default="3"),
        sa.Column("is_killed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("kill_reason", sa.String(300), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "red_team_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("total_probes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("passed_probes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_probes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("gate_passed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    op.create_table(
        "message_explainability",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("conversation_id", sa.Uuid(), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("message_id", sa.Uuid(), sa.ForeignKey("messages.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("sources_used", sa.JSON(), nullable=False),
        sa.Column("tools_called", sa.JSON(), nullable=False),
        sa.Column("reasoning_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="1"),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    op.create_table(
        "durable_executions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="running", index=True),
        sa.Column("current_step", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_steps", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("checkpoint_state", sa.JSON(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("durable_executions")
    op.drop_table("message_explainability")
    op.drop_table("red_team_runs")
    op.drop_table("agent_spend_policies")
