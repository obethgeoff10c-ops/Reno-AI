"""Agent templates marketplace.

agent_templates: shareable agent config snapshots (built-in, agency-private, public community).
template_reviews: 1-5 star ratings with comments.
"""
from alembic import op
import sqlalchemy as sa

revision = "0067_agent_templates"
down_revision = "0066_knowledge_collections"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_templates",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        # NULL agency_id = built-in / global template
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("role", sa.String(60), nullable=False, server_default=""),
        sa.Column("industry", sa.String(160), nullable=False, server_default=""),
        sa.Column("avatar_url", sa.Text(), nullable=False, server_default=""),
        # Full serializable agent config
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_featured", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("use_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_agent_templates_agency", "agent_templates", ["agency_id"])
    op.create_index("idx_agent_templates_public", "agent_templates", ["is_public"])

    op.create_table(
        "template_reviews",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("template_id", sa.UUID(as_uuid=True), sa.ForeignKey("agent_templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_template_reviews_template", "template_reviews", ["template_id"])


def downgrade():
    op.drop_index("idx_template_reviews_template")
    op.drop_table("template_reviews")
    op.drop_index("idx_agent_templates_public")
    op.drop_index("idx_agent_templates_agency")
    op.drop_table("agent_templates")
