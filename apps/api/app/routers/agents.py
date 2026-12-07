import asyncio
import re
import time
import uuid
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from pypdf import PdfReader
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, joinedload

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, AgentCaptureField, AgentMediaAsset, AgentQA, AgentTool, AgentVersion, Client, EscalationRule, KnowledgeChunk, KnowledgeCollection, KnowledgeDocument, PortalUser, Team, User, WhatsAppChannel, WhatsAppCloudChannel, WidgetChannel, now_utc
from ..schemas import (
    AgentConfigBody, AgentConfigExport, AgentConfigImportIn, AgentConfigQAExport, AgentConfigToolExport,
    AgentCreate, AgentOut, AgentPromptOut, AgentUpdate, CaptureConfigIn, CaptureConfigOut, CaptureFieldOut, ContactFieldOut,
    DocumentOut, DocumentUrlIn, EscalationConfigIn, EscalationConfigOut, FollowUpConfigIn, FollowUpConfigOut, FollowUpToolOut, MediaAssetOut,
    MediaAssetUpdate,
    QAPairCreate, QAPairOut,
    check_reply_delay,
)
from ..services import phone_calls
from ..services.ai import chat_completion
from ..services.capture import CAPTURE_CHANNELS, field_definitions
from ..services.follow_ups import FOLLOW_UP_CHANNELS, MAX_MINUTES, MIN_MINUTES, check_schedule, exposed_tool_names, usable_tools
<<<<<<< HEAD
from ..services.knowledge import build_system_prompt, embed_document_chunks, reindex_agent, reindex_document
from ..services.knowledge_extract import SUPPORTED_EXTENSIONS, crawl_url, extract_text_from_upload
from ..services.providers import resolve_provider_credentials
=======
from ..services.knowledge import build_system_prompt, embed_document_chunks, fetch_url_text, reindex_agent, reindex_document
>>>>>>> baf0d9b (feat(reno-ai): expand autonomous AI platform, voice integrations, intelligence and governance)
from ..services.attachments import content_disposition, is_inline_safe
from ..services.media_library import (
    MAX_DESCRIPTION_CHARS, MAX_FILE_UPLOAD_BYTES, MAX_MEDIA_ASSETS, MAX_NAME_CHARS, MediaValidationError, guess_mime, normalize_upload,
    upload_limit,
)


router = APIRouter(prefix="/agents", tags=["Agents"])
MAX_PDF_BYTES = 20 * 1024 * 1024


def _agent(db: Session, user: User, agent_id: uuid.UUID) -> Agent:
    agent = db.scalar(
        select(Agent)
        .options(joinedload(Agent.client).selectinload(Client.agents))
        .where(Agent.id == agent_id, Agent.agency_id == user.agency_id, Agent.deleted_at.is_(None))
    )
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


def _validate_client(db: Session, user: User, client_id: uuid.UUID) -> None:
    client = db.scalar(select(Client).where(Client.id == client_id, Client.agency_id == user.agency_id))
    if not client:
        raise HTTPException(status_code=400, detail="The selected client does not exist")


def _channels_of(db: Session, agent: Agent) -> list[WhatsAppChannel | WhatsAppCloudChannel | WidgetChannel]:
    """Every channel this agent answers: both WhatsApp lines and the web chat."""
    from ..models import PhoneChannel, SocialChannel
    return [
        *db.scalars(select(PhoneChannel).where(PhoneChannel.agent_id == agent.id)).all(),
        *db.scalars(select(SocialChannel).where(SocialChannel.agent_id == agent.id)).all(),
        *db.scalars(select(WhatsAppChannel).where(WhatsAppChannel.agent_id == agent.id)).all(),
        *db.scalars(select(WhatsAppCloudChannel).where(WhatsAppCloudChannel.agent_id == agent.id)).all(),
        *db.scalars(select(WidgetChannel).where(WidgetChannel.agent_id == agent.id)).all(),
    ]


@router.get("", response_model=list[AgentOut])
def list_agents(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.scalars(
        select(Agent)
        .options(joinedload(Agent.client).selectinload(Client.agents))
        .where(Agent.agency_id == user.agency_id, Agent.deleted_at.is_(None))
        .order_by(Agent.created_at.desc())
    ).unique().all()


def _check_voice_model(model: str) -> None:
    try:
        phone_calls.check_voice_model(model)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _transfer_number(value: str | None) -> str | None:
    try:
        return phone_calls.transfer_number(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
def create_agent(payload: AgentCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _validate_client(db, user, payload.client_id)
    if payload.kind == "voice" and payload.voice_provider != "bolna":
        _check_voice_model(payload.model)
    agent = Agent(agency_id=user.agency_id, **payload.model_dump(exclude={"transfer_number"}), transfer_number=_transfer_number(payload.transfer_number))
    db.add(agent)
    db.commit()
    return _agent(db, user, agent.id)


@router.post("/import", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
def import_agent_config(payload: AgentConfigImportIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Create a new agent in the target client from a versioned JSON config bundle."""
    _validate_client(db, user, payload.client_id)
    body = payload.config.agent
    if body.kind == "voice" and body.voice_provider != "bolna":
        _check_voice_model(body.model)
    data = body.model_dump(exclude={"transfer_number", "name"})
    agent = Agent(
        agency_id=user.agency_id,
        client_id=payload.client_id,
        name=(payload.name or body.name).strip(),
        transfer_number=_transfer_number(body.transfer_number),
        is_active=False,
        **data,
    )
    db.add(agent)
    db.flush()
    for qa in payload.config.qa_pairs:
        db.add(AgentQA(agent_id=agent.id, question=qa.question.strip(), answer=qa.answer.strip()))
    seen_tools: set[str] = set()
    for tool in payload.config.tools:
        if tool.name in seen_tools:
            continue
        seen_tools.add(tool.name)
        db.add(AgentTool(
            agent_id=agent.id,
            type=tool.type,
            name=tool.name,
            description=tool.description,
            url=tool.url,
            http_method=tool.http_method,
            prompt_instructions=tool.prompt_instructions,
            body_params=tool.body_params,
            query_params=tool.query_params,
            timeout_seconds=tool.timeout_seconds,
            transport=tool.transport,
            enabled=tool.enabled,
            enabled_tools=tool.enabled_tools,
        ))
    db.commit()
    return _agent(db, user, agent.id)


@router.get("/{agent_id}/export", response_model=AgentConfigExport)
def export_agent_config(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Export an agent's portable definition as a versioned config bundle (secrets excluded)."""
    agent = _agent(db, user, agent_id)
    qa_rows = db.scalars(select(AgentQA).where(AgentQA.agent_id == agent.id).order_by(AgentQA.created_at)).all()
    tool_rows = db.scalars(select(AgentTool).where(AgentTool.agent_id == agent.id).order_by(AgentTool.created_at)).all()
    return AgentConfigExport(
        schema_version="1.0",
        exported_at=now_utc(),
        agent=AgentConfigBody.model_validate(agent, from_attributes=True),
        qa_pairs=[AgentConfigQAExport(question=row.question, answer=row.answer) for row in qa_rows],
        tools=[
            AgentConfigToolExport(
                type="mcp" if row.type == "mcp" else "http",
                name=row.name,
                description=row.description,
                url=row.url,
                http_method=row.http_method,
                prompt_instructions=row.prompt_instructions,
                body_params=list(row.body_params or []),
                query_params=list(row.query_params or []),
                timeout_seconds=row.timeout_seconds,
                transport=row.transport,
                enabled=row.enabled,
                enabled_tools=list(row.enabled_tools) if row.enabled_tools is not None else None,
                has_headers=bool(row.encrypted_headers),
            )
            for row in tool_rows
        ],
    )


@router.get("/{agent_id}", response_model=AgentOut)
def get_agent(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _agent(db, user, agent_id)


_SNAPSHOT_FIELDS = (
    "name", "role", "description", "status", "tags", "provider", "model",
    "fallback_provider", "fallback_model", "instructions", "personality",
    "brief_summary", "brief_products", "brief_audience", "brief_policies",
    "brief_dos", "brief_donts", "prompt_language", "temperature", "max_tokens",
    "memory_limit", "memory_enabled", "memory_retention_days",
    "workflow_graph", "approval_required_tools", "handoff_agent_ids",
    "is_active", "schedule_enabled", "schedule_slots",
)


def _agent_snapshot(agent: Agent) -> dict:
    return {field: getattr(agent, field) for field in _SNAPSHOT_FIELDS}


def _record_version(db: Session, agent: Agent, user_id: uuid.UUID | None, note: str = "") -> None:
    latest = db.scalar(
        select(func.max(AgentVersion.version_number)).where(AgentVersion.agent_id == agent.id)
    ) or 0
    db.add(
        AgentVersion(
            agent_id=agent.id,
            agency_id=agent.agency_id,
            version_number=latest + 1,
            snapshot=_agent_snapshot(agent),
            change_note=note,
            created_by=user_id,
        )
    )


@router.patch("/{agent_id}", response_model=AgentOut)
async def update_agent(agent_id: uuid.UUID, payload: AgentUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    values = payload.model_dump(exclude_unset=True)
    change_note = str(values.pop("change_note", "") or "")
    client_id = values.get("client_id", agent.client_id)
    if client_id != agent.client_id and _channels_of(db, agent):
        raise HTTPException(
            status_code=409,
            detail="This agent answers a channel of its client. Assign another agent to it before changing the client.",
        )
    _validate_client(db, user, client_id)
    try:
        check_reply_delay(
            values.get("reply_delay_min_seconds", agent.reply_delay_min_seconds),
            values.get("reply_delay_max_seconds", agent.reply_delay_max_seconds),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    effective_voice_provider = values.get("voice_provider", agent.voice_provider)
    if agent.kind == "voice" and effective_voice_provider != "bolna" and "model" in values:
        _check_voice_model(values["model"])
    if "transfer_number" in values:
        values["transfer_number"] = _transfer_number(values["transfer_number"])
    if "status" in values and "is_active" not in values:
        values["is_active"] = values["status"] in ("published", "testing")
    if values:
        _record_version(db, agent, user.id, change_note)
    for key, value in values.items():
        setattr(agent, key, value)
    db.commit()
    if agent.kind == "voice" and agent.voice_provider != "bolna" and phone_calls.AGENT_LINE_FIELDS & values.keys():
        # Written into ElevenLabs a moment later: the save does not wait on it.
        phone_calls.refresh_lines_soon(db, agent_id=agent.id)
    return _agent(db, user, agent_id)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Delete the agent's configuration and knowledge; keep its conversations.

    The conversations it handled are the client's history and stay in the
    portal under the agent's name, so the row remains as a tombstone
    (``deleted_at``) and everything it owned is purged.
    """
    agent = _agent(db, user, agent_id)
    if _channels_of(db, agent):
        raise HTTPException(
            status_code=409,
            detail="This agent answers a channel of its client. Assign another agent to it before deleting this one.",
        )
    for model in (AgentTool, AgentQA, KnowledgeChunk, KnowledgeDocument, EscalationRule, AgentCaptureField):
        db.execute(delete(model).where(model.agent_id == agent.id))
    agent.capture_enabled = False
    agent.resolve_enabled = False
    agent.follow_up_enabled = False
    agent.follow_up_close_task = None
    agent.follow_up_close_tools = []
    for field in ("instructions", "personality", "brief_summary", "brief_products", "brief_audience", "brief_policies", "brief_dos", "brief_donts"):
        setattr(agent, field, "")
    agent.escalation_team_id = None
    agent.escalation_assignee_id = None
    agent.is_active = False
    agent.deleted_at = now_utc()
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{agent_id}/prompt", response_model=AgentPromptOut)
def get_prompt(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """What the model receives on every message, minus the knowledge retrieved per message."""
    agent = _agent(db, user, agent_id)
    return AgentPromptOut(prompt=build_system_prompt(agent, ""))


def _document_out(doc: KnowledgeDocument) -> dict:
    chunks = doc.chunks or []
    return {
        "id": doc.id,
        "filename": doc.filename,
        "source_type": getattr(doc, "source_type", "file") or "file",
        "source_url": getattr(doc, "source_url", None),
        "status": doc.status,
        "error_message": doc.error_message,
        "created_at": doc.created_at,
        "character_count": len(doc.extracted_text or ""),
        "indexed_model": chunks[0].embedding_model if chunks else None,
        "chunk_count": len(chunks),
    }


@router.post("/{agent_id}/documents/reindex", response_model=list[DocumentOut])
async def reindex_documents(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Re-embed every processed document with the agent's current embedding
    model. Needed after changing the model, or when an upload was indexed
    without a working provider key."""
    agent = _agent(db, user, agent_id)
    try:
        await reindex_agent(db, agent)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=f"Could not index the documents: {exc}.") from exc
    db.expire_all()
    docs = db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.agent_id == agent.id).order_by(KnowledgeDocument.created_at.desc())).all()
    return [_document_out(doc) for doc in docs]


@router.get("/{agent_id}/documents", response_model=list[DocumentOut])
def list_documents(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    docs = db.scalars(
        select(KnowledgeDocument)
        .where(KnowledgeDocument.agent_id == agent.id)
        .order_by(KnowledgeDocument.created_at.desc())
    ).all()
    return [_document_out(doc) for doc in docs]


TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".csv", ".json"}


def _decode_text_bytes(data: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return data.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    return ""


@router.post("/{agent_id}/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    agent_id: uuid.UUID,
    file: UploadFile = File(...),
    collection_id: uuid.UUID | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent(db, user, agent_id)
    original_name = file.filename or "document.pdf"
<<<<<<< HEAD
    lower_name = original_name.lower()
    if not lower_name.endswith(SUPPORTED_EXTENSIONS):
        raise HTTPException(
            status_code=400,
            detail=f"Supported formats: {', '.join(SUPPORTED_EXTENSIONS)}",
        )
    if collection_id is not None:
        col = db.scalar(
            select(KnowledgeCollection).where(
                KnowledgeCollection.id == collection_id,
                KnowledgeCollection.agent_id == agent.id,
            )
        )
        if not col:
            raise HTTPException(status_code=404, detail="Collection not found")
=======
    ext = Path(original_name).suffix.lower()
    is_pdf = file.content_type == "application/pdf" or ext == ".pdf"
    is_text = ext in TEXT_EXTENSIONS or (file.content_type or "").startswith("text/") or file.content_type == "application/json"
    if not is_pdf and not is_text:
        raise HTTPException(status_code=400, detail="Only PDF, TXT, Markdown, CSV, or JSON files are allowed")
>>>>>>> baf0d9b (feat(reno-ai): expand autonomous AI platform, voice integrations, intelligence and governance)
    data = await file.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="The file exceeds the 20 MB limit")

<<<<<<< HEAD
    safe_name = re.sub(r"[^\w. -]", "_", Path(original_name).name)[:220] or "document.txt"
    document = KnowledgeDocument(
        agent_id=agent.id,
        collection_id=collection_id,
        filename=safe_name,
        doc_type="upload",
        file_data=data,
        status="processed",
    )
    try:
        document.extracted_text = extract_text_from_upload(safe_name, data)
        if not document.extracted_text:
            document.status = "error"
            document.error_message = "No extractable text was found in the document."
    except Exception:
        document.status = "error"
        document.error_message = "The document could not be processed. Check that the file is not damaged or protected."
=======
    safe_name = re.sub(r"[^\w. -]", "_", Path(original_name).name)[:220] or "document.pdf"
    document = KnowledgeDocument(agent_id=agent.id, filename=safe_name, source_type="file", file_data=data, status="processed")
    if is_pdf:
        try:
            reader = PdfReader(BytesIO(data))
            document.extracted_text = "\n\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()
            if not document.extracted_text:
                document.status = "error"
                document.error_message = "No extractable text was found in the PDF. It may be a scanned document."
        except Exception:
            document.status = "error"
            document.error_message = "The PDF could not be processed. Check that the file is not damaged or protected."
    else:
        document.extracted_text = _decode_text_bytes(data)
        if not document.extracted_text:
            document.status = "error"
            document.error_message = "No readable text was found in the uploaded file."
>>>>>>> baf0d9b (feat(reno-ai): expand autonomous AI platform, voice integrations, intelligence and governance)
    db.add(document)
    db.commit()
    db.refresh(document)
    if document.status == "processed":
        # Best-effort: index embeddings for semantic search. Never fail the
        # upload if the provider has no embeddings support.
        try:
            await embed_document_chunks(db, agent, document)
        except Exception:
            db.rollback()
        phone_calls.refresh_lines_soon(db, agent_id=agent.id)
    return _document_out(document)


@router.post("/{agent_id}/documents/url", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def ingest_url_document(
    agent_id: uuid.UUID,
    payload: DocumentUrlIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Fetch a public web page and store its extracted text as a knowledge document."""
    agent = _agent(db, user, agent_id)
    try:
        title, text = await fetch_url_text(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if not text:
        raise HTTPException(status_code=422, detail="No readable text was found at that URL")
    label = (payload.title or title).strip()[:220] or payload.url.strip()[:220]
    document = KnowledgeDocument(
        agent_id=agent.id,
        filename=label,
        source_type="url",
        source_url=payload.url.strip(),
        file_data=b"",
        extracted_text=text,
        status="processed",
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    try:
        await embed_document_chunks(db, agent, document)
    except Exception:
        db.rollback()
    phone_calls.refresh_lines_soon(db, agent_id=agent.id)
    return _document_out(document)


@router.post("/{agent_id}/documents/{document_id}/sync", response_model=DocumentOut)
async def sync_url_document(
    agent_id: uuid.UUID,
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Re-fetch a URL knowledge document and re-embed its chunks."""
    agent = _agent(db, user, agent_id)
    document = db.scalar(
        select(KnowledgeDocument).where(KnowledgeDocument.id == document_id, KnowledgeDocument.agent_id == agent.id)
    )
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    if document.source_type != "url" or not document.source_url:
        raise HTTPException(status_code=400, detail="Only URL documents can be synced")
    try:
        _, text = await fetch_url_text(document.source_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not text:
        raise HTTPException(status_code=422, detail="No readable text was found at that URL")
    document.extracted_text = text
    document.status = "processed"
    document.error_message = None
    db.commit()
    db.refresh(document)
    try:
        await embed_document_chunks(db, agent, document)
    except Exception:
        db.rollback()
    phone_calls.refresh_lines_soon(db, agent_id=agent.id)
    return _document_out(document)


@router.post("/{agent_id}/documents/{document_id}/reindex", response_model=DocumentOut)
async def reindex_one_document(
    agent_id: uuid.UUID, document_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Re-embed a single document with the agent's current embedding model."""
    agent = _agent(db, user, agent_id)
    document = db.scalar(
        select(KnowledgeDocument).where(KnowledgeDocument.id == document_id, KnowledgeDocument.agent_id == agent.id)
    )
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    try:
        await reindex_document(db, agent, document)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=f"Could not index the document: {exc}.") from exc
    db.refresh(document)
    return _document_out(document)


@router.delete("/{agent_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(agent_id: uuid.UUID, document_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    document = db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.agent_id == agent.id,
        )
    )
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    db.delete(document)
    db.commit()
    phone_calls.refresh_lines_soon(db, agent_id=agent.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Media library: files the agent can send -------------------------------


def _media_asset(db: Session, agent: Agent, asset_id: uuid.UUID) -> AgentMediaAsset:
    asset = db.scalar(select(AgentMediaAsset).where(AgentMediaAsset.id == asset_id, AgentMediaAsset.agent_id == agent.id))
    if not asset:
        raise HTTPException(status_code=404, detail="File not found")
    return asset


def _check_media_name(db: Session, agent: Agent, name: str, *, except_id: uuid.UUID | None = None) -> str:
    """The name is what the model picks from, so it is required and unique
    per agent, ignoring case."""
    name = " ".join(name.split())
    if not name:
        raise HTTPException(status_code=422, detail="Give the file a name")
    if len(name) > MAX_NAME_CHARS:
        raise HTTPException(status_code=422, detail=f"The name can have at most {MAX_NAME_CHARS} characters")
    clash = db.scalar(
        select(AgentMediaAsset.id).where(
            AgentMediaAsset.agent_id == agent.id, func.lower(AgentMediaAsset.name) == name.lower(),
            AgentMediaAsset.id != except_id if except_id else True,
        )
    )
    if clash:
        raise HTTPException(status_code=409, detail="Another file of this agent already has that name")
    return name


@router.get("/{agent_id}/media", response_model=list[MediaAssetOut])
def list_media(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    return db.scalars(
        select(AgentMediaAsset).where(AgentMediaAsset.agent_id == agent.id).order_by(AgentMediaAsset.created_at)
    ).all()


@router.post("/{agent_id}/media", response_model=MediaAssetOut, status_code=status.HTTP_201_CREATED)
async def upload_media(
    agent_id: uuid.UUID,
    file: UploadFile = File(...),
    name: str = Form(...),
    description: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent(db, user, agent_id)
    count = db.scalar(select(func.count()).select_from(AgentMediaAsset).where(AgentMediaAsset.agent_id == agent.id)) or 0
    if count >= MAX_MEDIA_ASSETS:
        raise HTTPException(status_code=409, detail=f"This agent already has {MAX_MEDIA_ASSETS} files, the maximum. Remove one first.")
    name = _check_media_name(db, agent, name)
    description = " ".join(description.split())
    if len(description) > MAX_DESCRIPTION_CHARS:
        raise HTTPException(status_code=422, detail=f"The description can have at most {MAX_DESCRIPTION_CHARS} characters")
    data = await file.read(MAX_FILE_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The file is empty")
    mime = guess_mime(file.content_type, file.filename, data)
    limit = upload_limit(mime)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"The file exceeds the {limit // (1024 * 1024)} MB limit")
    try:
        normalized = normalize_upload(data, mime, file.filename)
    except MediaValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    asset = AgentMediaAsset(
        agent_id=agent.id, name=name, description=description, kind=normalized.kind, mime=normalized.mime,
        filename=normalized.filename, size_bytes=len(normalized.data), data=normalized.data,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@router.patch("/{agent_id}/media/{asset_id}", response_model=MediaAssetOut)
def update_media(
    agent_id: uuid.UUID, asset_id: uuid.UUID, payload: MediaAssetUpdate,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    agent = _agent(db, user, agent_id)
    asset = _media_asset(db, agent, asset_id)
    if payload.name is not None:
        asset.name = _check_media_name(db, agent, payload.name, except_id=asset.id)
    if payload.description is not None:
        asset.description = " ".join(payload.description.split())
    asset.updated_at = now_utc()
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/{agent_id}/media/{asset_id}/content")
def media_content(agent_id: uuid.UUID, asset_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The stored bytes, for the preview in the library. Images render inline;
    anything else downloads."""
    agent = _agent(db, user, agent_id)
    asset = _media_asset(db, agent, asset_id)
    inline = is_inline_safe(asset.mime)
    return Response(
        content=asset.data,
        media_type=asset.mime if inline else "application/octet-stream",
        headers={
            "Cache-Control": "private, max-age=3600",
            "Vary": "Origin",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": content_disposition(asset.filename, inline=inline),
        },
    )


@router.delete("/{agent_id}/media/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_media(agent_id: uuid.UUID, asset_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    db.delete(_media_asset(db, agent, asset_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{agent_id}/qa", response_model=list[QAPairOut])
def list_qa(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    return db.scalars(select(AgentQA).where(AgentQA.agent_id == agent.id).order_by(AgentQA.position, AgentQA.created_at)).all()


@router.post("/{agent_id}/qa", response_model=QAPairOut, status_code=status.HTTP_201_CREATED)
def create_qa(agent_id: uuid.UUID, payload: QAPairCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    position = db.scalar(select(func.count(AgentQA.id)).where(AgentQA.agent_id == agent.id)) or 0
    pair = AgentQA(agent_id=agent.id, question=payload.question.strip(), answer=payload.answer.strip(), position=position)
    db.add(pair)
    db.commit()
    db.refresh(pair)
    phone_calls.refresh_lines_soon(db, agent_id=agent.id)
    return pair


@router.delete("/{agent_id}/qa/{qa_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_qa(agent_id: uuid.UUID, qa_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    pair = db.scalar(select(AgentQA).where(AgentQA.id == qa_id, AgentQA.agent_id == agent.id))
    if not pair:
        raise HTTPException(status_code=404, detail="Q&A pair not found")
    db.delete(pair)
    db.commit()
    phone_calls.refresh_lines_soon(db, agent_id=agent.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

def _rule_out(rule: EscalationRule) -> dict:
    return {
        "id": rule.id,
        "position": rule.position,
        "condition": rule.condition,
        "team_id": rule.team_id,
        "team_name": rule.team.name if rule.team else None,
        "assignee_id": rule.assignee_id,
        "assignee_name": (rule.assignee.name.strip() or rule.assignee.email) if rule.assignee else None,
        "is_active": rule.is_active,
        "broken": rule.team_id is None and rule.assignee_id is None,
    }


def _escalation_out(db: Session, agent: Agent) -> dict:
    rules = db.scalars(
        select(EscalationRule).where(EscalationRule.agent_id == agent.id).order_by(EscalationRule.position)
    ).all()
    default_team = db.get(Team, agent.escalation_team_id) if agent.escalation_team_id else None
    default_person = db.get(PortalUser, agent.escalation_assignee_id) if agent.escalation_assignee_id else None
    return {
        "default_team_id": agent.escalation_team_id,
        "default_team_name": default_team.name if default_team else None,
        "default_assignee_id": agent.escalation_assignee_id,
        "default_assignee_name": (default_person.name.strip() or default_person.email) if default_person else None,
        "builtin_enabled": agent.escalation_builtin_enabled,
        "rules": [_rule_out(rule) for rule in rules],
    }


@router.get("/{agent_id}/escalation-rules", response_model=EscalationConfigOut)
def get_escalation_config(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _escalation_out(db, _agent(db, user, agent_id))


@router.put("/{agent_id}/escalation-rules", response_model=EscalationConfigOut)
def replace_escalation_config(
    agent_id: uuid.UUID,
    config: EscalationConfigIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """The whole ordered list at once: the editor works on the list, so the
    server converges to it. Every destination must be a team or person of the
    agent's client, and exactly one of the two."""
    agent = _agent(db, user, agent_id)
    payload = config.rules
    team_ids = {row for row in db.scalars(select(Team.id).where(Team.client_id == agent.client_id))}
    person_ids = {row for row in db.scalars(select(PortalUser.id).where(PortalUser.client_id == agent.client_id))}
    if config.default_team_id and config.default_assignee_id:
        raise HTTPException(status_code=422, detail="The general destination is a team or a person, not both")
    if config.default_team_id and config.default_team_id not in team_ids:
        raise HTTPException(status_code=422, detail="The destination team does not belong to this client")
    if config.default_assignee_id and config.default_assignee_id not in person_ids:
        raise HTTPException(status_code=422, detail="The destination person does not belong to this client")
    agent.escalation_team_id = config.default_team_id
    agent.escalation_assignee_id = config.default_assignee_id
    agent.escalation_builtin_enabled = config.builtin_enabled
    for rule in payload:
        if (rule.team_id is None) == (rule.assignee_id is None):
            raise HTTPException(status_code=422, detail="Each rule needs exactly one destination: a team or a person")
        if rule.team_id and rule.team_id not in team_ids:
            raise HTTPException(status_code=422, detail="The destination team does not belong to this client")
        if rule.assignee_id and rule.assignee_id not in person_ids:
            raise HTTPException(status_code=422, detail="The destination person does not belong to this client")
    for existing in db.scalars(select(EscalationRule).where(EscalationRule.agent_id == agent.id)):
        db.delete(existing)
    for position, rule in enumerate(payload):
        db.add(
            EscalationRule(
                agent_id=agent.id,
                position=position,
                condition=rule.condition.strip(),
                team_id=rule.team_id,
                assignee_id=rule.assignee_id,
                is_active=rule.is_active,
            )
        )
    db.commit()
    phone_calls.refresh_lines_soon(db, agent_id=agent.id)
    return _escalation_out(db, agent)


# --- Contact capture ---------------------------------------------------------


def _capture_out(db: Session, agent: Agent) -> CaptureConfigOut:
    definitions = field_definitions(db, agent.client_id, agent.prompt_language)
    fields = []
    for row in agent.capture_fields:
        definition = definitions.get(row.field_key)
        if definition is None:
            continue
        fields.append(CaptureFieldOut(
            field_key=row.field_key, label=definition.label, kind=definition.kind, description=definition.description,
            builtin=definition.builtin, channels=list(row.channels or []),
        ))
    available = [
        ContactFieldOut(key=d.key, label=d.label, kind=d.kind, description=d.description, builtin=d.builtin)
        for d in definitions.values()
    ]
    return CaptureConfigOut(enabled=agent.capture_enabled, fields=fields, available=available, channels=list(CAPTURE_CHANNELS))


@router.get("/{agent_id}/capture", response_model=CaptureConfigOut)
def get_capture_config(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _capture_out(db, _agent(db, user, agent_id))


@router.put("/{agent_id}/capture", response_model=CaptureConfigOut)
def replace_capture_config(
    agent_id: uuid.UUID, config: CaptureConfigIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """The whole list at once. Every key must be a built-in or one of the
    client's own fields, each at most once."""
    agent = _agent(db, user, agent_id)
    definitions = field_definitions(db, agent.client_id)
    seen: set[str] = set()
    for item in config.fields:
        if item.field_key not in definitions:
            raise HTTPException(status_code=422, detail=f"Unknown contact field: {item.field_key}")
        if item.field_key in seen:
            raise HTTPException(status_code=422, detail=f"Repeated contact field: {item.field_key}")
        seen.add(item.field_key)
    agent.capture_enabled = config.enabled
    for existing in list(agent.capture_fields):
        db.delete(existing)
    db.flush()
    for position, item in enumerate(config.fields):
        db.add(AgentCaptureField(agent_id=agent.id, field_key=item.field_key, channels=list(item.channels), position=position))
    db.commit()
    db.refresh(agent)
    phone_calls.refresh_lines_soon(db, agent_id=agent.id)
    return _capture_out(db, agent)


# --- Follow-ups and closing ---------------------------------------------------


def _follow_up_out(db: Session, agent: Agent) -> FollowUpConfigOut:
    tools = usable_tools(db, agent)
    known = {str(tool.id) for tool in tools}
    return FollowUpConfigOut(
        close_task=agent.follow_up_close_task,
        # A tool removed or switched off since the task was saved is no longer a choice.
        close_tool_ids=[tool_id for tool_id in (agent.follow_up_close_tools or []) if tool_id in known],
        available_tools=[
            FollowUpToolOut(id=tool.id, name=tool.name, type=tool.type, tool_names=exposed_tool_names(tool)) for tool in tools
        ],
        resolve_enabled=agent.resolve_enabled,
        enabled=agent.follow_up_enabled,
        first_minutes=agent.follow_up_first_minutes,
        second_minutes=agent.follow_up_second_minutes,
        close_minutes=agent.follow_up_close_minutes,
        first_text=agent.follow_up_first_text,
        second_text=agent.follow_up_second_text,
        close_text=agent.follow_up_close_text,
        channels=list(agent.follow_up_channels or []),
        available_channels=list(FOLLOW_UP_CHANNELS),
        min_minutes=MIN_MINUTES,
        max_minutes=MAX_MINUTES,
    )


@router.get("/{agent_id}/follow-ups", response_model=FollowUpConfigOut)
def get_follow_up_config(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _follow_up_out(db, _agent(db, user, agent_id))


@router.put("/{agent_id}/follow-ups", response_model=FollowUpConfigOut)
def replace_follow_up_config(
    agent_id: uuid.UUID, config: FollowUpConfigIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """The whole schedule at once. Conversations already waiting pick the new
    delays up on their next step."""
    agent = _agent(db, user, agent_id)
    channels = list(dict.fromkeys(config.channels))
    try:
        check_schedule(config.enabled, config.first_minutes, config.second_minutes, config.close_minutes, channels)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # The task belongs to the closing step: without one there is nothing to run it.
    task = ((config.close_task or "").strip() or None) if config.close_minutes else None
    tool_ids = list(dict.fromkeys(str(tool_id) for tool_id in config.close_tool_ids)) if task else []
    if task:
        usable = {str(tool.id) for tool in usable_tools(db, agent)}
        if not tool_ids:
            raise HTTPException(status_code=422, detail="Choose at least one tool for the closing task.")
        if any(tool_id not in usable for tool_id in tool_ids):
            raise HTTPException(status_code=422, detail="The closing task can only use this agent's enabled tools.")
    agent.follow_up_close_task = task
    agent.follow_up_close_tools = tool_ids
    agent.resolve_enabled = config.resolve_enabled
    agent.follow_up_enabled = config.enabled
    agent.follow_up_first_minutes = config.first_minutes
    agent.follow_up_second_minutes = config.second_minutes
    agent.follow_up_close_minutes = config.close_minutes
    # A text only means something next to its delay.
    agent.follow_up_first_text = ((config.first_text or "").strip() or None) if config.first_minutes else None
    agent.follow_up_second_text = ((config.second_text or "").strip() or None) if config.second_minutes else None
    agent.follow_up_close_text = ((config.close_text or "").strip() or None) if config.close_minutes else None
    agent.follow_up_channels = channels
    db.commit()
    db.refresh(agent)
    return _follow_up_out(db, agent)


# ---------------------------------------------------------------------------
# Avatar, Clone, Export/Import, Versions, Collections, URL Crawl, Compare
# ---------------------------------------------------------------------------

MAX_AVATAR_BYTES = 2 * 1024 * 1024
AVATAR_MIMES = {"image/png", "image/jpeg", "image/webp"}


@router.put("/{agent_id}/avatar")
async def upload_avatar(
    agent_id: uuid.UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent(db, user, agent_id)
    if file.content_type not in AVATAR_MIMES:
        raise HTTPException(status_code=400, detail="Only PNG, JPEG, or WebP avatars are allowed")
    raw = await file.read(MAX_AVATAR_BYTES + 1)
    if len(raw) > MAX_AVATAR_BYTES:
        raise HTTPException(status_code=413, detail="Avatar exceeds the 2 MB limit")
    agent.avatar_data = raw
    agent.avatar_mime = file.content_type
    db.commit()
    return {"ok": True, "mime": agent.avatar_mime}


@router.get("/{agent_id}/avatar")
def get_avatar(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    if not agent.avatar_data:
        raise HTTPException(status_code=404, detail="No avatar uploaded")
    return Response(content=agent.avatar_data, media_type=agent.avatar_mime or "image/png")


@router.delete("/{agent_id}/avatar", status_code=status.HTTP_204_NO_CONTENT)
def delete_avatar(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    agent.avatar_data = None
    agent.avatar_mime = None
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class CloneRequest(BaseModel):
    name: str | None = Field(default=None, max_length=180)
    client_id: uuid.UUID | None = None


@router.post("/{agent_id}/clone", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
def clone_agent(
    agent_id: uuid.UUID,
    payload: CloneRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    src = _agent(db, user, agent_id)
    target_client_id = payload.client_id if payload and payload.client_id else src.client_id
    _validate_client(db, user, target_client_id)
    clone_name = (payload.name.strip() if payload and payload.name else "") or f"{src.name} (Copy)"
    data = _agent_snapshot(src)
    data["name"] = clone_name[:180]
    data["status"] = "draft"
    data["is_active"] = False
    new_agent = Agent(
        agency_id=user.agency_id,
        client_id=target_client_id,
        kind=src.kind,
        voice_id=src.voice_id,
        voice_name=src.voice_name,
        greeting=src.greeting,
        embedding_model=src.embedding_model,
        **data,
    )
    db.add(new_agent)
    db.flush()
    for qa in db.scalars(select(AgentQA).where(AgentQA.agent_id == src.id)).all():
        db.add(AgentQA(agent_id=new_agent.id, question=qa.question, answer=qa.answer, position=qa.position))
    for tool in db.scalars(select(AgentTool).where(AgentTool.agent_id == src.id)).all():
        db.add(
            AgentTool(
                agent_id=new_agent.id,
                kind=tool.kind,
                name=tool.name,
                description=tool.description,
                method=tool.method,
                url=tool.url,
                headers=tool.headers,
                input_schema=tool.input_schema,
                enabled=tool.enabled,
            )
        )
    db.commit()
    return _agent(db, user, new_agent.id)


@router.get("/{agent_id}/export")
def export_agent(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    qas = db.scalars(select(AgentQA).where(AgentQA.agent_id == agent.id).order_by(AgentQA.position)).all()
    tools = db.scalars(select(AgentTool).where(AgentTool.agent_id == agent.id)).all()
    return {
        "format": "reno-agent-v1",
        "agent": _agent_snapshot(agent),
        "qa_pairs": [{"question": q.question, "answer": q.answer} for q in qas],
        "tools": [
            {
                "kind": t.kind,
                "name": t.name,
                "description": t.description,
                "method": t.method,
                "url": t.url,
                "input_schema": t.input_schema,
                "enabled": t.enabled,
            }
            for t in tools
        ],
    }


class ImportAgentRequest(BaseModel):
    client_id: uuid.UUID
    bundle: dict


@router.post("/import", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
def import_agent(payload: ImportAgentRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _validate_client(db, user, payload.client_id)
    raw_agent = payload.bundle.get("agent") if isinstance(payload.bundle, dict) else None
    if not isinstance(raw_agent, dict) or not raw_agent.get("name"):
        raise HTTPException(status_code=422, detail="Invalid agent export bundle")
    filtered = {k: v for k, v in raw_agent.items() if k in _SNAPSHOT_FIELDS}
    filtered["status"] = "draft"
    filtered["is_active"] = False
    new_agent = Agent(agency_id=user.agency_id, client_id=payload.client_id, **filtered)
    db.add(new_agent)
    db.flush()
    for idx, qa in enumerate(payload.bundle.get("qa_pairs") or []):
        if isinstance(qa, dict) and qa.get("question") and qa.get("answer"):
            db.add(AgentQA(agent_id=new_agent.id, question=qa["question"], answer=qa["answer"], position=idx))
    for tool in payload.bundle.get("tools") or []:
        if isinstance(tool, dict) and tool.get("name") and tool.get("url"):
            db.add(
                AgentTool(
                    agent_id=new_agent.id,
                    kind=tool.get("kind", "http"),
                    name=tool["name"],
                    description=tool.get("description", ""),
                    method=tool.get("method", "POST"),
                    url=tool["url"],
                    input_schema=tool.get("input_schema") or {"type": "object", "properties": {}},
                    enabled=bool(tool.get("enabled", True)),
                )
            )
    db.commit()
    return _agent(db, user, new_agent.id)


@router.get("/{agent_id}/versions")
def list_versions(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    rows = db.scalars(
        select(AgentVersion).where(AgentVersion.agent_id == agent.id).order_by(AgentVersion.version_number.desc()).limit(50)
    ).all()
    return [
        {
            "id": str(v.id),
            "version_number": v.version_number,
            "change_note": v.change_note,
            "snapshot": v.snapshot,
            "created_at": v.created_at,
        }
        for v in rows
    ]


@router.post("/{agent_id}/versions/{version_id}/rollback", response_model=AgentOut)
def rollback_version(
    agent_id: uuid.UUID, version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    version = db.scalar(
        select(AgentVersion).where(AgentVersion.id == version_id, AgentVersion.agent_id == agent.id)
    )
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    _record_version(db, agent, user.id, f"Before rollback to v{version.version_number}")
    for key, val in (version.snapshot or {}).items():
        if key in _SNAPSHOT_FIELDS and hasattr(agent, key):
            setattr(agent, key, val)
    db.commit()
    return _agent(db, user, agent.id)


class CrawlUrlRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    collection_id: uuid.UUID | None = None


@router.post("/{agent_id}/documents/crawl", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def crawl_document_url(
    agent_id: uuid.UUID, payload: CrawlUrlRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    if not payload.url.startswith(("http://", "https://")):
        raise HTTPException(status_code=422, detail="URL must start with http:// or https://")
    try:
        title, text = await crawl_url(payload.url)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not crawl URL: {exc}") from exc
    if not text.strip():
        raise HTTPException(status_code=422, detail="No readable text was found at that URL")
    doc = KnowledgeDocument(
        agent_id=agent.id,
        collection_id=payload.collection_id,
        filename=title[:220],
        source_url=payload.url,
        doc_type="url",
        file_data=text.encode("utf-8"),
        extracted_text=text,
        status="processed",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    try:
        await embed_document_chunks(db, agent, doc)
    except Exception:
        db.rollback()
    return _document_out(doc)


class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    description: str = ""


@router.get("/{agent_id}/collections")
def list_collections(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    cols = db.scalars(
        select(KnowledgeCollection).where(KnowledgeCollection.agent_id == agent.id).order_by(KnowledgeCollection.created_at.desc())
    ).all()
    return [{"id": str(c.id), "name": c.name, "description": c.description, "created_at": c.created_at} for c in cols]


@router.post("/{agent_id}/collections", status_code=status.HTTP_201_CREATED)
def create_collection(
    agent_id: uuid.UUID, payload: CollectionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    col = KnowledgeCollection(
        agent_id=agent.id,
        agency_id=user.agency_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
    )
    db.add(col)
    db.commit()
    db.refresh(col)
    return {"id": str(col.id), "name": col.name, "description": col.description, "created_at": col.created_at}


@router.delete("/{agent_id}/collections/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collection(
    agent_id: uuid.UUID, collection_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    col = db.scalar(
        select(KnowledgeCollection).where(KnowledgeCollection.id == collection_id, KnowledgeCollection.agent_id == agent.id)
    )
    if not col:
        raise HTTPException(status_code=404, detail="Collection not found")
    db.delete(col)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class CompareModelTarget(BaseModel):
    provider: str
    model: str


class CompareRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    targets: list[CompareModelTarget] = Field(min_length=1, max_length=4)


@router.post("/{agent_id}/compare")
async def compare_models(
    agent_id: uuid.UUID, payload: CompareRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    system = build_system_prompt(agent, "", with_time=True)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": payload.prompt}]

    async def _run_target(target: CompareModelTarget) -> dict:
        creds = resolve_provider_credentials(db, user.agency_id, target.provider)
        if not creds:
            return {"provider": target.provider, "model": target.model, "error": "No credentials configured for this provider"}
        t0 = time.perf_counter()
        try:
            comp = await chat_completion(
                target.provider,
                creds[0],
                creds[1],
                target.model,
                messages,
                temperature=agent.temperature,
                max_tokens=agent.max_tokens,
            )
            return {
                "provider": target.provider,
                "model": target.model,
                "text": comp.text,
                "input_tokens": comp.input_tokens,
                "output_tokens": comp.output_tokens,
                "cost_usd": comp.cost_usd,
                "duration_ms": int((time.perf_counter() - t0) * 1000),
            }
        except HTTPException as exc:
            return {"provider": target.provider, "model": target.model, "error": str(exc.detail)}
        except Exception as exc:
            return {"provider": target.provider, "model": target.model, "error": str(exc)}

    results = await asyncio.gather(*(_run_target(t) for t in payload.targets))
    return {"results": list(results)}
