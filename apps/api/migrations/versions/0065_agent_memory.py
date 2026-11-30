"""Agent long-term memory.

Short-term memory is the sliding window of conversation messages (memory_limit).
Long-term memory stores extracted facts, summaries, and preferences that survive
across conversations, scoped per (agent, contact).
"""
from alembic import op
import sqlalchemy as sa

revision = "0065_agent_memory"
down_revision = "0064_agent_versions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_memories",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("contact_identifier", sa.String(255), nullable=False, server_default=""),
        sa.Column("kind", sa.String(20), nullable=False, server_default="fact"),  # fact | summary | preference
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_agent_memories_agent", "agent_memories", ["agent_id"])
    op.create_index("idx_agent_memories_contact", "agent_memories", ["agent_id", "contact_identifier"])
    op.create_index("idx_agent_memories_agency", "agent_memories", ["agency_id"])


def downgrade():
    op.drop_index("idx_agent_memories_agency")
    op.drop_index("idx_agent_memories_contact")
    op.drop_index("idx_agent_memories_agent")
    op.drop_table("agent_memories")
