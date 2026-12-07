"""Usage-based billing & monthly quota metering per agency."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import AgencyQuota, UsageRecord


def _month_start() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def get_or_create_quota(db: Session, agency_id: uuid.UUID) -> AgencyQuota:
    quota = db.scalar(select(AgencyQuota).where(AgencyQuota.agency_id == agency_id))
    if quota:
        return quota
    quota = AgencyQuota(agency_id=agency_id)
    db.add(quota)
    db.flush()
    return quota


def get_quota_status(db: Session, agency_id: uuid.UUID) -> dict:
    quota = get_or_create_quota(db, agency_id)
    start = _month_start()
    row = db.execute(
        select(
            func.coalesce(func.sum(UsageRecord.input_tokens + UsageRecord.output_tokens), 0),
            func.coalesce(func.sum(UsageRecord.cost_usd), 0.0),
        ).where(UsageRecord.agency_id == agency_id, UsageRecord.created_at >= start)
    ).one()
    tokens_used = int(row[0] or 0)
    cost_used = round(float(row[1] or 0.0), 4)
    within = True
    if quota.enforce_limit:
        if quota.monthly_token_limit > 0 and tokens_used >= quota.monthly_token_limit:
            within = False
        if quota.monthly_cost_limit_usd > 0 and cost_used >= quota.monthly_cost_limit_usd:
            within = False
    return {
        "plan_name": quota.plan_name,
        "monthly_token_limit": quota.monthly_token_limit,
        "monthly_cost_limit_usd": quota.monthly_cost_limit_usd,
        "enforce_limit": quota.enforce_limit,
        "tokens_used": tokens_used,
        "cost_used_usd": cost_used,
        "within_quota": within,
    }
