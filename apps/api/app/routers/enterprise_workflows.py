"""Enterprise Automation Workflows router."""

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import AutomationWorkflow, User, WorkflowRun, WorkflowVersion
from ..services.audit import record_activity
from ..services.workflow_engine import execute_workflow

router = APIRouter(prefix="/workflows", tags=["Automation Workflows"])


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    description: str = ""
    trigger_type: str = Field(default="manual", pattern=r"^(manual|schedule|webhook|event)$")
    trigger_config: dict = {}
    graph: dict = {}


class WorkflowUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = None
    status: str | None = Field(default=None, pattern=r"^(draft|published|paused)$")
    trigger_type: str | None = Field(default=None, pattern=r"^(manual|schedule|webhook|event)$")
    trigger_config: dict | None = None
    graph: dict | None = None


def _wf_out(w: AutomationWorkflow) -> dict:
    return {
        "id": str(w.id),
        "name": w.name,
        "description": w.description,
        "status": w.status,
        "trigger_type": w.trigger_type,
        "trigger_config": w.trigger_config or {},
        "graph": w.graph or {},
        "version": w.version,
        "created_at": w.created_at,
        "updated_at": w.updated_at,
    }


def _owned(db: Session, user: User, wf_id: uuid.UUID) -> AutomationWorkflow:
    wf = db.scalar(
        select(AutomationWorkflow).where(
            AutomationWorkflow.id == wf_id,
            AutomationWorkflow.agency_id == user.agency_id,
        )
    )
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return wf


@router.get("")
def list_workflows(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(AutomationWorkflow)
        .where(AutomationWorkflow.agency_id == user.agency_id)
        .order_by(AutomationWorkflow.updated_at.desc())
    ).all()
    return [_wf_out(w) for w in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_workflow(payload: WorkflowCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    wf = AutomationWorkflow(
        agency_id=user.agency_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        trigger_type=payload.trigger_type,
        trigger_config=payload.trigger_config,
        graph=payload.graph,
        webhook_secret=secrets.token_hex(16),
    )
    db.add(wf)
    db.flush()
    db.add(WorkflowVersion(workflow_id=wf.id, agency_id=user.agency_id, version=1, graph=wf.graph))
    record_activity(db, user.agency_id, user.id, "workflow.created", "workflow", str(wf.id), wf.name)
    db.commit()
    db.refresh(wf)
    return _wf_out(wf)


@router.patch("/{workflow_id}")
def update_workflow(
    workflow_id: uuid.UUID, payload: WorkflowUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    wf = _owned(db, user, workflow_id)
    values = payload.model_dump(exclude_unset=True)
    if "graph" in values:
        wf.version += 1
        db.add(WorkflowVersion(workflow_id=wf.id, agency_id=user.agency_id, version=wf.version, graph=values["graph"]))
    for k, v in values.items():
        setattr(wf, k, v)
    db.commit()
    db.refresh(wf)
    return _wf_out(wf)


@router.post("/{workflow_id}/clone", status_code=status.HTTP_201_CREATED)
def clone_workflow(workflow_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    src = _owned(db, user, workflow_id)
    copy = AutomationWorkflow(
        agency_id=user.agency_id,
        name=f"{src.name} (Copy)",
        description=src.description,
        status="draft",
        trigger_type=src.trigger_type,
        trigger_config=src.trigger_config,
        graph=src.graph,
        webhook_secret=secrets.token_hex(16),
    )
    db.add(copy)
    db.commit()
    db.refresh(copy)
    return _wf_out(copy)


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(workflow_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    wf = _owned(db, user, workflow_id)
    db.delete(wf)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{workflow_id}/versions")
def list_workflow_versions(workflow_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    wf = _owned(db, user, workflow_id)
    rows = db.scalars(
        select(WorkflowVersion).where(WorkflowVersion.workflow_id == wf.id).order_by(WorkflowVersion.version.desc())
    ).all()
    return [{"id": str(v.id), "version": v.version, "graph": v.graph, "created_at": v.created_at} for v in rows]


@router.get("/{workflow_id}/runs")
def list_workflow_runs(workflow_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    wf = _owned(db, user, workflow_id)
    rows = db.scalars(
        select(WorkflowRun).where(WorkflowRun.workflow_id == wf.id).order_by(WorkflowRun.started_at.desc()).limit(50)
    ).all()
    return [
        {
            "id": str(r.id),
            "status": r.status,
            "logs": r.logs,
            "error": r.error,
            "started_at": r.started_at,
            "completed_at": r.completed_at,
        }
        for r in rows
    ]


@router.post("/{workflow_id}/run")
async def trigger_workflow(
    workflow_id: uuid.UUID,
    payload: dict | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    wf = _owned(db, user, workflow_id)
    run = await execute_workflow(db, wf, payload or {})
    return {"id": str(run.id), "status": run.status, "logs": run.logs, "error": run.error}


@router.post("/{workflow_id}/runs/{run_id}/retry")
async def retry_workflow_run(
    workflow_id: uuid.UUID, run_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    wf = _owned(db, user, workflow_id)
    prev = db.scalar(select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.workflow_id == wf.id))
    if not prev:
        raise HTTPException(status_code=404, detail="Run not found")
    run = await execute_workflow(db, wf, prev.trigger_payload or {})
    return {"id": str(run.id), "status": run.status, "logs": run.logs, "error": run.error}
