"""Knowledge collections and URL-sourced documents.

Adds:
- knowledge_collections: named groups within an agent's knowledge base
- collection_id FK on knowledge_documents (optional assignment)
- source_url: where a URL-crawled document came from
- doc_type: upload | url | text
"""
from alembic import op
import sqlalchemy as sa

revision = "0066_knowledge_collections"
down_revision = "0065_agent_memory"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "knowledge_collections",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_knowledge_collections_agent", "knowledge_collections", ["agent_id"])

    op.add_column("knowledge_documents",
        sa.Column("collection_id", sa.UUID(as_uuid=True),
                  sa.ForeignKey("knowledge_collections.id", ondelete="SET NULL"), nullable=True))
    op.add_column("knowledge_documents",
        sa.Column("source_url", sa.Text(), nullable=True))
    op.add_column("knowledge_documents",
        sa.Column("doc_type", sa.String(20), nullable=False, server_default="upload"))


def downgrade():
    op.drop_column("knowledge_documents", "doc_type")
    op.drop_column("knowledge_documents", "source_url")
    op.drop_column("knowledge_documents", "collection_id")
    op.drop_index("idx_knowledge_collections_agent")
    op.drop_table("knowledge_collections")
