"""Add Phase 6 Business Agent tables: contact pipeline_stage/lead_score and bookings."""

from alembic import op
import sqlalchemy as sa

revision = "0070_phase6_business_agents"
down_revision = "0069_phase5_whatsapp_depth"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("contacts", sa.Column("pipeline_stage", sa.String(30), nullable=False, server_default="new"))
    op.add_column("contacts", sa.Column("lead_score", sa.Integer(), nullable=False, server_default="0"))

    op.create_table(
        "bookings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent_id", sa.Uuid(), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("service_name", sa.String(180), nullable=False),
        sa.Column("customer_name", sa.String(180), nullable=False, server_default=""),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(80), nullable=False, server_default="UTC"),
        sa.Column("status", sa.String(20), nullable=False, server_default="confirmed", index=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("bookings")
    op.drop_column("contacts", "lead_score")
    op.drop_column("contacts", "pipeline_stage")
