"""Add telephony_provider to bolna_agents.

Supports native Bolna telephony providers ("vobiz", "plivo", "twilio"),
defaulting to "vobiz" for India (+91) numbers.
"""
from alembic import op
import sqlalchemy as sa

revision = "0064_bolna_telephony_provider"
down_revision = "0063_bolna_voice_agent"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "bolna_agents",
        sa.Column("telephony_provider", sa.String(30), nullable=False, server_default="vobiz"),
    )


def downgrade():
    op.drop_column("bolna_agents", "telephony_provider")
