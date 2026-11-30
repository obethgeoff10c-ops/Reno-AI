"""Agent version history.

Each time an agent is saved (PATCH), the previous config is snapshotted into
agent_versions so an operator can browse history and roll back.
"""
from alembic import op
import sqlalchemy as sa

revision = "0064_agent_versions"
down_revision = "0063_agent_status_role_avatar"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_versions",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("change_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_agent_versions_agent", "agent_versions", ["agent_id"])
    op.create_index("idx_agent_versions_agency", "agent_versions", ["agency_id"])


def downgrade():
    op.drop_index("idx_agent_versions_agency")
    op.drop_index("idx_agent_versions_agent")
    op.drop_table("agent_versions")
