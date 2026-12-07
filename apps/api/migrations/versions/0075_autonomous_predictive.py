"""Add autonomous_tasks table for Phase 12 Autonomous Background Agents."""

from alembic import op
import sqlalchemy as sa

revision = "0075_autonomous_predictive"
down_revision = "0074_phase12_next_level"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "autonomous_tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("goal_type", sa.String(40), nullable=False, server_default="reengage_leads"),
        sa.Column("budget_usd", sa.Float(), nullable=False, server_default="10"),
        sa.Column("spent_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("require_approval", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active", index=True),
        sa.Column("items_processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("activity_log", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("autonomous_tasks")
