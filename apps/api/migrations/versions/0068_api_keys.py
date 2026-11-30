"""Developer API keys.

Hashed secret tokens that authenticate external callers to the agent REST API
without requiring session cookies.
"""
from alembic import op
import sqlalchemy as sa

revision = "0068_api_keys"
down_revision = "0067_agent_templates"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "api_keys",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("key_prefix", sa.String(16), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False, server_default='["read","write"]'),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_api_keys_agency", "api_keys", ["agency_id"])
    op.create_unique_constraint("uq_api_keys_hash", "api_keys", ["key_hash"])


def downgrade():
    op.drop_constraint("uq_api_keys_hash", "api_keys", type_="unique")
    op.drop_index("idx_api_keys_agency")
    op.drop_table("api_keys")
