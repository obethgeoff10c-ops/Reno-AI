"""Agent status, role, description, avatar, and tags.

Extends agents with the metadata needed for the advanced agent builder:
- status: draft | published | paused | archived
- role: sales | marketing | support | hr | finance | education | research | assistant | custom
- description: short human-readable purpose
- avatar_data/avatar_mime: uploaded image bytes
- tags: JSON list of string labels
"""
from alembic import op
import sqlalchemy as sa

revision = "0063_agent_status_role_avatar"
down_revision = "0062_contact_whatsapp_blocks"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agents", sa.Column("status", sa.String(20), nullable=False, server_default="published"))
    op.add_column("agents", sa.Column("role", sa.String(60), nullable=False, server_default=""))
    op.add_column("agents", sa.Column("description", sa.Text(), nullable=False, server_default=""))
    op.add_column("agents", sa.Column("avatar_data", sa.LargeBinary(), nullable=True))
    op.add_column("agents", sa.Column("avatar_mime", sa.String(100), nullable=True))
    op.add_column("agents", sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"))


def downgrade():
    op.drop_column("agents", "tags")
    op.drop_column("agents", "avatar_mime")
    op.drop_column("agents", "avatar_data")
    op.drop_column("agents", "description")
    op.drop_column("agents", "role")
    op.drop_column("agents", "status")
