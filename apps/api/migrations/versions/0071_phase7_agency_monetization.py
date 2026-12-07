"""Add Phase 7 Agency Monetization tables: client_snapshots and client_billing_plans."""

from alembic import op
import sqlalchemy as sa

revision = "0071_phase7_agency_monetization"
down_revision = "0070_phase6_business_agents"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "client_snapshots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("source_client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "client_billing_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agency_id", sa.Uuid(), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("client_id", sa.Uuid(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, unique=True, index=True),
        sa.Column("plan_name", sa.String(60), nullable=False, server_default="standard"),
        sa.Column("markup_pct", sa.Float(), nullable=False, server_default="30"),
        sa.Column("monthly_spend_cap_usd", sa.Float(), nullable=False, server_default="100"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("client_billing_plans")
    op.drop_table("client_snapshots")
