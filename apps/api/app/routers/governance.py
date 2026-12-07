"""Phase 2 governance endpoints: guardrails, versioning & rollback, evals, and audit logs."""

from datetime import datetime
import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import AgentEvalCase, AgentEvalRun, AgentQA, AgentVersion, AuditLog, User
from ..services.ai import chat_completion
from ..services.audit import record_audit
from ..services.guardrails import check_input, normalize_config, sanitize_output
from ..services.knowledge import build_system_prompt, retrieve_knowledge
from ..services.providers import resolve_agent_credentials
from ..services.usage import record_usage
from .agents import _agent


router = APIRouter(tags=["Governance"])

_SNAPSHOT_FIELDS = (
    "name", "instructions", "personality", "brief_summary", "brief_products",
    "brief_audience", "brief_policies", "brief_dos", "brief_donts", "model",
    "provider", "prompt_language", "temperature", "max_tokens", "memory_limit",
    "phone_handover_minutes", "reply_delay_min_seconds", "reply_delay_max_seconds",
    "image_enabled", "image_model", "audio_enabled", "audio_model", "embedding_model",
    "guardrails_config",
)


class GuardrailsIn(BaseModel):
    pii_redaction: bool = False
    prompt_injection_defense: bool = False
    blocked_topics: list[str] = Field(default_factory=list, max_length=50)
    refusal_message: str = Field(default="", max_length=500)
    max_output_chars: int = Field(default=0, ge=0, le=50000)


class GuardrailsTestIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class GuardrailsTestOut(BaseModel):
    allowed: bool
    cleaned_text: str
    reason: str | None = None
    refusal: str | None = None
    flags: list[str] = []


class VersionCreateIn(BaseModel):
    environment: Literal["draft", "staging", "production"] = "draft"
    label: str = Field(default="", max_length=120)


class VersionPromoteIn(BaseModel):
    environment: Literal["draft", "staging", "production"]


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    agent_id: uuid.UUID
    version_number: int
    environment: str
    label: str
    created_by: str
    created_at: datetime


class EvalCaseIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    expected_answer: str = Field(min_length=1, max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class EvalCaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    agent_id: uuid.UUID
    question: str
    expected_answer: str
    tags: list[str]
    created_at: datetime


class EvalRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    agent_id: uuid.UUID
    total_cases: int
    passed_cases: int
    avg_score: float
    results: list[dict]
    created_by: str
    created_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_email: str
    action: str
    resource_type: str
    resource_id: str
    details: dict
    created_at: datetime


# --- Guardrails --------------------------------------------------------------


@router.get("/agents/{agent_id}/guardrails")
def get_guardrails(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    return normalize_config(agent.guardrails_config)


@router.put("/agents/{agent_id}/guardrails")
def update_guardrails(
    agent_id: uuid.UUID, payload: GuardrailsIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    cfg = normalize_config(payload.model_dump())
    agent.guardrails_config = cfg
    record_audit(db, user, "guardrails.update", "agent", str(agent.id), cfg)
    db.commit()
    return cfg


@router.post("/agents/{agent_id}/guardrails/test", response_model=GuardrailsTestOut)
def test_guardrails(
    agent_id: uuid.UUID, payload: GuardrailsTestIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    decision = check_input(payload.text, agent.guardrails_config, agent.prompt_language)
    return GuardrailsTestOut(
        allowed=decision.allowed,
        cleaned_text=decision.cleaned_text,
        reason=decision.reason,
        refusal=decision.refusal,
        flags=decision.flags,
    )


# --- Versioning & Rollback ---------------------------------------------------


@router.get("/agents/{agent_id}/versions", response_model=list[VersionOut])
def list_versions(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    return list(
        db.scalars(
            select(AgentVersion).where(AgentVersion.agent_id == agent.id).order_by(AgentVersion.version_number.desc())
        ).all()
    )


@router.post("/agents/{agent_id}/versions", response_model=VersionOut, status_code=status.HTTP_201_CREATED)
def create_version(
    agent_id: uuid.UUID, payload: VersionCreateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    latest = db.scalar(select(func.max(AgentVersion.version_number)).where(AgentVersion.agent_id == agent.id)) or 0
    qa_rows = db.scalars(select(AgentQA).where(AgentQA.agent_id == agent.id).order_by(AgentQA.position)).all()
    snapshot = {
        "fields": {field: getattr(agent, field) for field in _SNAPSHOT_FIELDS},
        "qa_pairs": [{"question": row.question, "answer": row.answer} for row in qa_rows],
    }
    version = AgentVersion(
        agent_id=agent.id,
        version_number=latest + 1,
        environment=payload.environment,
        label=payload.label.strip(),
        snapshot=snapshot,
        created_by=user.email,
    )
    db.add(version)
    record_audit(
        db, user, "version.create", "agent", str(agent.id),
        {"version_number": version.version_number, "environment": version.environment, "label": version.label},
    )
    db.commit()
    db.refresh(version)
    return version


@router.post("/agents/{agent_id}/versions/{version_id}/promote", response_model=VersionOut)
def promote_version(
    agent_id: uuid.UUID,
    version_id: uuid.UUID,
    payload: VersionPromoteIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent(db, user, agent_id)
    version = db.scalar(select(AgentVersion).where(AgentVersion.id == version_id, AgentVersion.agent_id == agent.id))
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    version.environment = payload.environment
    record_audit(
        db, user, "version.promote", "agent", str(agent.id),
        {"version_number": version.version_number, "environment": payload.environment},
    )
    db.commit()
    db.refresh(version)
    return version


@router.post("/agents/{agent_id}/versions/{version_id}/rollback", response_model=VersionOut)
def rollback_version(
    agent_id: uuid.UUID, version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    version = db.scalar(select(AgentVersion).where(AgentVersion.id == version_id, AgentVersion.agent_id == agent.id))
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    fields = (version.snapshot or {}).get("fields") or {}
    for field in _SNAPSHOT_FIELDS:
        if field in fields:
            setattr(agent, field, fields[field])
    qa_list = (version.snapshot or {}).get("qa_pairs") or []
    for existing in db.scalars(select(AgentQA).where(AgentQA.agent_id == agent.id)).all():
        db.delete(existing)
    for idx, qa in enumerate(qa_list):
        if qa.get("question") and qa.get("answer"):
            db.add(AgentQA(agent_id=agent.id, position=idx, question=qa["question"], answer=qa["answer"]))
    record_audit(
        db, user, "version.rollback", "agent", str(agent.id), {"version_number": version.version_number}
    )
    db.commit()
    db.refresh(version)
    return version


# --- Evals -------------------------------------------------------------------


def _token_overlap_score(expected: str, actual: str) -> float:
    exp_tokens = {w.lower() for w in re.findall(r"[\w]{3,}", expected)}
    act_tokens = {w.lower() for w in re.findall(r"[\w]{3,}", actual)}
    if not exp_tokens:
        return 1.0 if actual.strip() else 0.0
    hits = len(exp_tokens & act_tokens)
    return round(hits / len(exp_tokens), 3)


@router.get("/agents/{agent_id}/evals/cases", response_model=list[EvalCaseOut])
def list_eval_cases(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    return list(
        db.scalars(select(AgentEvalCase).where(AgentEvalCase.agent_id == agent.id).order_by(AgentEvalCase.created_at)).all()
    )


@router.post("/agents/{agent_id}/evals/cases", response_model=EvalCaseOut, status_code=status.HTTP_201_CREATED)
def create_eval_case(
    agent_id: uuid.UUID, payload: EvalCaseIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    case = AgentEvalCase(
        agent_id=agent.id,
        question=payload.question.strip(),
        expected_answer=payload.expected_answer.strip(),
        tags=[t.strip() for t in payload.tags if t.strip()],
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


@router.delete("/agents/{agent_id}/evals/cases/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_eval_case(
    agent_id: uuid.UUID, case_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    case = db.scalar(select(AgentEvalCase).where(AgentEvalCase.id == case_id, AgentEvalCase.agent_id == agent.id))
    if not case:
        raise HTTPException(status_code=404, detail="Eval case not found")
    db.delete(case)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/agents/{agent_id}/evals/runs", response_model=list[EvalRunOut])
def list_eval_runs(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    return list(
        db.scalars(
            select(AgentEvalRun).where(AgentEvalRun.agent_id == agent.id).order_by(AgentEvalRun.created_at.desc()).limit(20)
        ).all()
    )


@router.post("/agents/{agent_id}/evals/run", response_model=EvalRunOut, status_code=status.HTTP_201_CREATED)
async def run_eval_suite(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    cases = list(
        db.scalars(select(AgentEvalCase).where(AgentEvalCase.agent_id == agent.id).order_by(AgentEvalCase.created_at)).all()
    )
    if not cases:
        raise HTTPException(status_code=400, detail="Add at least one eval case before running the suite")
    credentials = resolve_agent_credentials(db, agent)
    if not credentials or not agent.model.strip():
        raise HTTPException(status_code=400, detail="Agent needs a configured provider key and model")

    base_url, api_key = credentials
    results: list[dict] = []
    passed = 0
    score_sum = 0.0

    for case in cases:
        decision = check_input(case.question, agent.guardrails_config, agent.prompt_language)
        if not decision.allowed:
            actual = decision.refusal or ""
        else:
            knowledge = await retrieve_knowledge(db, agent, decision.cleaned_text)
            system_prompt = build_system_prompt(agent, knowledge.text)
            completion = await chat_completion(
                base_url,
                api_key,
                agent.model.strip(),
                [{"role": "system", "content": system_prompt}, {"role": "user", "content": decision.cleaned_text}],
                temperature=agent.temperature,
                max_tokens=agent.max_tokens,
            )
            record_usage(db, agent.agency_id, agent.id, agent.provider, agent.model.strip(), completion, purpose="eval")
            actual, _ = sanitize_output(completion.text, agent.guardrails_config)

        score = _token_overlap_score(case.expected_answer, actual)
        ok = score >= 0.35
        if ok:
            passed += 1
        score_sum += score
        results.append({
            "case_id": str(case.id),
            "question": case.question,
            "expected_answer": case.expected_answer,
            "actual_answer": actual,
            "score": score,
            "passed": ok,
        })

    run = AgentEvalRun(
        agent_id=agent.id,
        total_cases=len(cases),
        passed_cases=passed,
        avg_score=round(score_sum / len(cases), 3),
        results=results,
        created_by=user.email,
    )
    db.add(run)
    record_audit(
        db, user, "evals.run", "agent", str(agent.id),
        {"total_cases": run.total_cases, "passed_cases": run.passed_cases, "avg_score": run.avg_score},
    )
    db.commit()
    db.refresh(run)
    return run


# --- Audit Logs --------------------------------------------------------------


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    resource_type: str | None = None,
    action: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(AuditLog).where(AuditLog.agency_id == user.agency_id)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    return list(db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).all())
