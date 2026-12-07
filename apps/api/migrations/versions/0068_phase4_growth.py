"""Add Phase 4 tables: agent_feedback and agency_quotas."""

from alembic import op
import sqlalchemy as sa

revision = "0068_phase4_growth"
down_revision = "0067_phase3_orchestration"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_feedback",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("conversation_id", sa.Uuid(), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("message_id", sa.Uuid(), sa.ForeignKey("messages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("rating", sa.String(10), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False, server_default=""),
        sa.Column("suggested_question", sa.Text(), nullable=False, server_default=""),
        sa.Column("suggested_answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending", index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "agency_quotas",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("plan_name", sa.String(40), nullable=False, server_default="starter"),
        sa.Column("monthly_token_limit", sa.Integer(), nullable=False, server_default="1000000"),
        sa.Column("monthly_cost_limit_usd", sa.Float(), nullable=False, server_default="50"),
        sa.Column("enforce_limit", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("agency_quotas")
    op.drop_table("agent_feedback")
