"""Agent workflow graph, model fallback, memory config, and autonomous tasks/approvals.

Adds:
- workflow_graph, fallback_provider, fallback_model, memory_enabled,
  memory_retention_days, approval_required_tools, handoff_agent_ids on agents
- agent_approvals: human-in-the-loop approval queue for sensitive tool calls
- agent_tasks: multi-step task planning, execution history, and agent-to-agent handoffs
"""
from alembic import op
import sqlalchemy as sa

revision = "0071_agent_workflow_capabilities"
down_revision = "0070_test_sessions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agents", sa.Column("workflow_graph", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("agents", sa.Column("fallback_provider", sa.String(50), nullable=False, server_default=""))
    op.add_column("agents", sa.Column("fallback_model", sa.String(180), nullable=False, server_default=""))
    op.add_column("agents", sa.Column("memory_enabled", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("agents", sa.Column("memory_retention_days", sa.Integer(), nullable=False, server_default="90"))
    op.add_column("agents", sa.Column("approval_required_tools", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("agents", sa.Column("handoff_agent_ids", sa.JSON(), nullable=False, server_default="[]"))

    op.create_table(
        "agent_approvals",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("tool_name", sa.String(180), nullable=False),
        sa.Column("arguments", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("reviewed_by", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("result", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("idx_agent_approvals_agent", "agent_approvals", ["agent_id"])
    op.create_index("idx_agent_approvals_agency_status", "agent_approvals", ["agency_id", "status"])

    op.create_table(
        "agent_tasks",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_task_id", sa.UUID(as_uuid=True), sa.ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("input_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("output_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("steps", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Numeric(14, 8), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("idx_agent_tasks_agent", "agent_tasks", ["agent_id"])
    op.create_index("idx_agent_tasks_agency", "agent_tasks", ["agency_id"])


def downgrade():
    op.drop_index("idx_agent_tasks_agency")
    op.drop_index("idx_agent_tasks_agent")
    op.drop_table("agent_tasks")
    op.drop_index("idx_agent_approvals_agency_status")
    op.drop_index("idx_agent_approvals_agent")
    op.drop_table("agent_approvals")
    op.drop_column("agents", "handoff_agent_ids")
    op.drop_column("agents", "approval_required_tools")
    op.drop_column("agents", "memory_retention_days")
    op.drop_column("agents", "memory_enabled")
    op.drop_column("agents", "fallback_model")
    op.drop_column("agents", "fallback_provider")
    op.drop_column("agents", "workflow_graph")
