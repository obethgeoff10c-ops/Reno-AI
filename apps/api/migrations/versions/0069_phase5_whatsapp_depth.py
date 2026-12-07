"""Add Phase 5 WhatsApp-depth tables: contact consent columns, consent_events, and outbound_queue."""

from alembic import op
import sqlalchemy as sa

revision = "0069_phase5_whatsapp_depth"
down_revision = "0068_phase4_growth"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("contacts", sa.Column("consent_status", sa.String(20), nullable=False, server_default="unknown"))
    op.add_column("contacts", sa.Column("consent_source", sa.String(80), nullable=False, server_default=""))
    op.add_column("contacts", sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "consent_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("source", sa.String(80), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    op.create_table(
        "outbound_queue",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("channel_type", sa.String(30), nullable=False),
        sa.Column("channel_id", sa.Uuid(), nullable=False, index=True),
        sa.Column("contact_id", sa.Uuid(), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("idempotency_key", sa.String(120), nullable=False, unique=True, index=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending", index=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_table("outbound_queue")
    op.drop_table("consent_events")
    op.drop_column("contacts", "consent_at")
    op.drop_column("contacts", "consent_source")
    op.drop_column("contacts", "consent_status")
