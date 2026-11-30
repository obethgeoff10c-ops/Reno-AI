"""Agent webhooks.

Generic outbound webhooks triggered by conversation events, per agent.
Separate from the existing template_webhooks (inbound triggers for Meta templates).
"""
from alembic import op
import sqlalchemy as sa

revision = "0069_agent_webhooks"
down_revision = "0068_api_keys"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_webhooks",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("events", sa.JSON(), nullable=False, server_default='["message.received","message.sent","conversation.opened","conversation.resolved"]'),
        sa.Column("secret_hash", sa.String(64), nullable=True),
        sa.Column("secret_hint", sa.String(12), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_agent_webhooks_agent", "agent_webhooks", ["agent_id"])
    op.create_index("idx_agent_webhooks_agency", "agent_webhooks", ["agency_id"])


def downgrade():
    op.drop_index("idx_agent_webhooks_agency")
    op.drop_index("idx_agent_webhooks_agent")
    op.drop_table("agent_webhooks")
