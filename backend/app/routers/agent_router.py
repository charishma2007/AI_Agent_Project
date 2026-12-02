"""Central AI Agent endpoints: conversation, streaming execution, attachments, and owner approvals."""

import asyncio
import json
from pathlib import Path
import queue
import threading
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.agent.action_executor import cancel_pending_action, confirm_pending_action
from app.agent.orchestrator import run_agent_turn
from app.auth import get_current_owner
from app.config import get_settings
from app.database import SessionLocal, get_db
from app.models import AIConversation, AIMessage, BusinessOwner, BusinessSettings, PendingAction

router = APIRouter(prefix="/api/agent", tags=["Central AI Agent"])

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".pdf", ".csv", ".txt", ".xlsx", ".docx"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


class AttachmentRef(BaseModel):
    filename: str
    url: str
    content_type: Optional[str] = None


class AgentCommandRequest(BaseModel):
    conversation_id: Optional[int] = None
    message: str
    attachments: List[AttachmentRef] = []


def _get_or_create_conversation(db: Session, conversation_id: Optional[int]) -> AIConversation:
    if conversation_id:
        conv = db.query(AIConversation).filter(AIConversation.id == conversation_id).first()
        if conv:
            return conv
    settings = db.query(BusinessSettings).first()
    conv = AIConversation(
        title="Command Session",
        mode=settings.mode if settings else "retail",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get("/status")
def get_agent_status(_owner: BusinessOwner = Depends(get_current_owner)):
    settings = get_settings()
    configured = bool(settings.groq_api_key and settings.groq_api_key != "your_api_key_here")
    return {
        "available": configured,
        "provider": "Groq",
        "model": settings.groq_model,
        "vision_model": settings.groq_vision_model,
        "message": "AI Business Agent Ready" if configured else "GROQ_API_KEY not configured",
    }


@router.get("/conversations")
def list_conversations(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    convs = db.query(AIConversation).order_by(AIConversation.updated_at.desc()).limit(25).all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "mode": c.mode,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in convs
    ]


@router.post("/conversations")
def create_conversation(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    conv = _get_or_create_conversation(db, None)
    return {"id": conv.id, "title": conv.title, "mode": conv.mode, "messages": []}


@router.get("/conversations/{conversation_id}")
def get_conversation_detail(
    conversation_id: int,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    conv = (
        db.query(AIConversation)
        .options(joinedload(AIConversation.messages))
        .filter(AIConversation.id == conversation_id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    pending = (
        db.query(PendingAction)
        .filter(PendingAction.conversation_id == conv.id)
        .order_by(PendingAction.created_at.desc())
        .all()
    )
    status_by_token = {p.action_token: p.status for p in pending}

    messages_out = []
    for m in sorted(conv.messages, key=lambda x: x.created_at):
        cards = json.loads(m.structured_cards_json) if m.structured_cards_json else None
        if cards and cards.get("pending_actions"):
            for pa in cards["pending_actions"]:
                tok = pa.get("action_token")
                if tok in status_by_token:
                    pa["status"] = status_by_token[tok]
        messages_out.append({
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "attachments": json.loads(m.attachments_json) if m.attachments_json else [],
            "stages": json.loads(m.execution_stages_json) if m.execution_stages_json else [],
            "cards": cards,
            "created_at": m.created_at.isoformat(),
        })

    return {
        "id": conv.id,
        "title": conv.title,
        "mode": conv.mode,
        "messages": messages_out,
    }


@router.post("/upload")
async def upload_attachment(
    file: UploadFile = File(...),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    settings = get_settings()
    orig_name = Path(file.filename or "upload").name
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")

    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File exceeds 10MB upload limit.")

    unique_name = f"{uuid.uuid4().hex[:10]}_{orig_name.replace(' ', '_')}"
    dest = settings.uploads_dir / "attachments" / unique_name
    dest.write_bytes(data)

    return {
        "filename": orig_name,
        "url": f"/uploads/attachments/{unique_name}",
        "content_type": file.content_type or "application/octet-stream",
        "size_bytes": len(data),
    }


@router.post("/command")
def run_command_sync(
    body: AgentCommandRequest,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Command message cannot be empty.")
    conv = _get_or_create_conversation(db, body.conversation_id)
    result = run_agent_turn(
        db,
        conv,
        body.message.strip(),
        attachments=[a.model_dump() for a in body.attachments],
    )
    if not result.get("ok"):
        raise HTTPException(status_code=503, detail=result.get("error", "AI Agent execution failed."))
    return result


@router.post("/stream")
async def run_command_stream(
    body: AgentCommandRequest,
    _owner: BusinessOwner = Depends(get_current_owner),
):
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Command message cannot be empty.")

    db_init = SessionLocal()
    try:
        conv = _get_or_create_conversation(db_init, body.conversation_id)
        conv_id = conv.id
    finally:
        db_init.close()

    q: queue.Queue = queue.Queue()
    atts = [a.model_dump() for a in body.attachments]
    msg_text = body.message.strip()

    def worker():
        db = SessionLocal()
        try:
            conv_obj = db.query(AIConversation).filter(AIConversation.id == conv_id).first()

            def emit_stage(label: str, state: str):
                q.put(("stage", {"label": label, "status": state}))

            res = run_agent_turn(
                db,
                conv_obj,
                msg_text,
                attachments=atts,
                emit_stage=emit_stage,
            )
            q.put(("done", res))
        except Exception as exc:
            q.put(("done", {"ok": False, "error": str(exc), "conversation_id": conv_id}))
        finally:
            db.close()

    threading.Thread(target=worker, daemon=True).start()

    async def event_generator():
        while True:
            try:
                ev_type, payload = q.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.05)
                continue
            yield f"event: {ev_type}\ndata: {json.dumps(payload, default=str)}\n\n"
            if ev_type == "done":
                break

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/actions/{action_token}/confirm")
def confirm_action_endpoint(
    action_token: str,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    try:
        res = confirm_pending_action(db, action_token)
        # Update structured_cards_json on assistant messages referencing this token
        msgs = db.query(AIMessage).filter(AIMessage.structured_cards_json.isnot(None)).all()
        for m in msgs:
            if action_token in (m.structured_cards_json or ""):
                cards = json.loads(m.structured_cards_json)
                for pa in cards.get("pending_actions", []):
                    if pa.get("action_token") == action_token:
                        pa["status"] = res["status"]
                        pa["execution_result"] = res.get("result")
                m.structured_cards_json = json.dumps(cards, default=str)
        db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/actions/{action_token}/cancel")
def cancel_action_endpoint(
    action_token: str,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    try:
        res = cancel_pending_action(db, action_token)
        msgs = db.query(AIMessage).filter(AIMessage.structured_cards_json.isnot(None)).all()
        for m in msgs:
            if action_token in (m.structured_cards_json or ""):
                cards = json.loads(m.structured_cards_json)
                for pa in cards.get("pending_actions", []):
                    if pa.get("action_token") == action_token:
                        pa["status"] = "CANCELLED"
                m.structured_cards_json = json.dumps(cards, default=str)
        db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
