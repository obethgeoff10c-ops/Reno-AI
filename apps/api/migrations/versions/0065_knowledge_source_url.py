"""Add source_type and source_url to knowledge_documents for website/URL ingestion."""

from alembic import op
import sqlalchemy as sa

revision = "0065_knowledge_source_url"
down_revision = "0064_bolna_telephony_provider"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "knowledge_documents",
        sa.Column("source_type", sa.String(20), nullable=False, server_default="file"),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("source_url", sa.String(2048), nullable=True),
    )


def downgrade():
    op.drop_column("knowledge_documents", "source_url")
    op.drop_column("knowledge_documents", "source_type")
