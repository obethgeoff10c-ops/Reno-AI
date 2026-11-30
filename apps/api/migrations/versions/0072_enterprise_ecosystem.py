"""Enterprise automation ecosystem: workflows, integrations, CRM, campaigns, RBAC, notifications.

Revision ID: 0072_enterprise_ecosystem (25 chars <= 32)
"""
from alembic import op
import sqlalchemy as sa

revision = "0072_enterprise_ecosystem"
down_revision = "0071_agent_workflow_capabilities"
branch_labels = None
depends_on = None


def upgrade():
    # 1. Omnichannel connectors (Email SMTP/IMAP, Slack, MS Teams, Twilio SMS)
    op.create_table(
        "omnichannel_connectors",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.UUID(as_uuid=True), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=True),
        sa.Column("agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("channel_type", sa.String(40), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("encrypted_config", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="unverified"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_omni_conn_agency", "omnichannel_connectors", ["agency_id"])

    # 2. Automation Workflows, Versions & Runs
    op.create_table(
        "automation_workflows",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("trigger_type", sa.String(40), nullable=False, server_default="manual"),
        sa.Column("trigger_config", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("graph", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("webhook_secret", sa.String(64), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_auto_wf_agency", "automation_workflows", ["agency_id"])

    op.create_table(
        "workflow_versions",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workflow_id", sa.UUID(as_uuid=True), sa.ForeignKey("automation_workflows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("graph", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_wf_versions_wf", "workflow_versions", ["workflow_id"])

    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workflow_id", sa.UUID(as_uuid=True), sa.ForeignKey("automation_workflows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="running"),
        sa.Column("trigger_payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("logs", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("idx_wf_runs_wf", "workflow_runs", ["workflow_id"])
    op.create_index("idx_wf_runs_agency", "workflow_runs", ["agency_id"])

    # 3. Business Integrations Hub
    op.create_table(
        "business_integrations",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(60), nullable=False),
        sa.Column("auth_type", sa.String(30), nullable=False, server_default="api_key"),
        sa.Column("encrypted_credentials", sa.Text(), nullable=False, server_default=""),
        sa.Column("scopes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(30), nullable=False, server_default="disconnected"),
        sa.Column("account_label", sa.String(180), nullable=False, server_default=""),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_bus_int_agency", "business_integrations", ["agency_id"])

    op.create_table(
        "integration_sync_logs",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("integration_id", sa.UUID(as_uuid=True), sa.ForeignKey("business_integrations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_int_sync_int", "integration_sync_logs", ["integration_id"])

    # 4. Business CRM (extending existing contacts + companies, deals, notes, tasks)
    op.create_table(
        "crm_companies",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("domain", sa.String(180), nullable=False, server_default=""),
        sa.Column("industry", sa.String(120), nullable=False, server_default=""),
        sa.Column("size", sa.String(60), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_crm_companies_agency", "crm_companies", ["agency_id"])

    op.add_column("contacts", sa.Column("lead_score", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("contacts", sa.Column("lifecycle_stage", sa.String(40), nullable=False, server_default="lead"))
    op.add_column("contacts", sa.Column("segment", sa.String(80), nullable=False, server_default=""))
    op.add_column("contacts", sa.Column("company_id", sa.UUID(as_uuid=True), sa.ForeignKey("crm_companies.id", ondelete="SET NULL"), nullable=True))

    op.create_table(
        "crm_deals",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contact_id", sa.UUID(as_uuid=True), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("company_id", sa.UUID(as_uuid=True), sa.ForeignKey("crm_companies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("owner_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("stage", sa.String(40), nullable=False, server_default="qualified"),
        sa.Column("value_usd", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("expected_close_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_crm_deals_agency", "crm_deals", ["agency_id"])

    op.create_table(
        "crm_notes",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contact_id", sa.UUID(as_uuid=True), sa.ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_crm_notes_contact", "crm_notes", ["contact_id"])

    op.create_table(
        "crm_tasks",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contact_id", sa.UUID(as_uuid=True), sa.ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assignee_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_crm_tasks_agency", "crm_tasks", ["agency_id"])

    # 5. AI Sales & Marketing Campaigns
    op.create_table(
        "marketing_campaigns",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_id", sa.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("campaign_type", sa.String(40), nullable=False, server_default="outreach"),
        sa.Column("channel", sa.String(30), nullable=False, server_default="email"),
        sa.Column("segment", sa.String(80), nullable=False, server_default=""),
        sa.Column("subject", sa.String(255), nullable=False, server_default=""),
        sa.Column("body_template", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("approved_by", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("consent_confirmed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("sent_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reply_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_campaigns_agency", "marketing_campaigns", ["agency_id"])

    # 6. Team Collaboration, RBAC & Audit Logs
    op.add_column("users", sa.Column("rbac_role", sa.String(30), nullable=False, server_default="owner"))
    op.create_table(
        "team_invites",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("rbac_role", sa.String(30), nullable=False, server_default="agent"),
        sa.Column("department", sa.String(120), nullable=False, server_default=""),
        sa.Column("token", sa.String(64), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("invited_by", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_team_invites_agency", "team_invites", ["agency_id"])

    op.create_table(
        "activity_logs",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("target_type", sa.String(60), nullable=False, server_default=""),
        sa.Column("target_id", sa.String(80), nullable=False, server_default=""),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_activity_logs_agency", "activity_logs", ["agency_id"])

    # 7. Notification Center
    op.create_table(
        "notifications",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("agency_id", sa.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("category", sa.String(40), nullable=False, server_default="system"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("link", sa.String(255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()")),
    )
    op.create_index("idx_notifications_agency", "notifications", ["agency_id"])


def downgrade():
    op.drop_index("idx_notifications_agency")
    op.drop_table("notifications")
    op.drop_index("idx_activity_logs_agency")
    op.drop_table("activity_logs")
    op.drop_index("idx_team_invites_agency")
    op.drop_table("team_invites")
    op.drop_column("users", "rbac_role")
    op.drop_index("idx_campaigns_agency")
    op.drop_table("marketing_campaigns")
    op.drop_index("idx_crm_tasks_agency")
    op.drop_table("crm_tasks")
    op.drop_index("idx_crm_notes_contact")
    op.drop_table("crm_notes")
    op.drop_index("idx_crm_deals_agency")
    op.drop_table("crm_deals")
    op.drop_column("contacts", "company_id")
    op.drop_column("contacts", "segment")
    op.drop_column("contacts", "lifecycle_stage")
    op.drop_column("contacts", "lead_score")
    op.drop_index("idx_crm_companies_agency")
    op.drop_table("crm_companies")
    op.drop_index("idx_int_sync_int")
    op.drop_table("integration_sync_logs")
    op.drop_index("idx_bus_int_agency")
    op.drop_table("business_integrations")
    op.drop_index("idx_wf_runs_agency")
    op.drop_index("idx_wf_runs_wf")
    op.drop_table("workflow_runs")
    op.drop_index("idx_wf_versions_wf")
    op.drop_table("workflow_versions")
    op.drop_index("idx_auto_wf_agency")
    op.drop_table("automation_workflows")
    op.drop_index("idx_omni_conn_agency")
    op.drop_table("omnichannel_connectors")
