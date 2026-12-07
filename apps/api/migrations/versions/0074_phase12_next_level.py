"""Add Phase 12 Next-Level tables: agent_flows for Visual Agent Studio."""

from alembic import op
import sqlalchemy as sa

revision = "0074_phase12_next_level"
down_revision = "0073_phase9_scale_trust"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_flows",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("nodes", sa.JSON(), nullable=False),
        sa.Column("edges", sa.JSON(), nullable=False),
        sa.Column("compiled_prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("agent_flows")
