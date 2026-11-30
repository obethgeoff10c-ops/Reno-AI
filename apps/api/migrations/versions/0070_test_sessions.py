"""Test sessions.

Saved playground conversations with token and cost tracking, so operators
can compare agent versions and document test results.
"""
from alembic import op
import sqlalchemy as sa

revision = "0070_test_sessions"
down_revision = "0069_agent_webhooks"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "test_sessions",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(180), nullable=False, server_default=""),
        sa.Column("messages", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("model_used", sa.String(180), nullable=False, server_default=""),
        sa.Column("total_input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_cost_usd", sa.Numeric(14, 8), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_test_sessions_agent", "test_sessions", ["agent_id"])
    op.create_index("idx_test_sessions_agency", "test_sessions", ["agency_id"])


def downgrade():
    op.drop_index("idx_test_sessions_agency")
    op.drop_index("idx_test_sessions_agent")
    op.drop_table("test_sessions")
