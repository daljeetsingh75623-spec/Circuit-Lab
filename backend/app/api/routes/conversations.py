import hashlib
import json
import subprocess
import time
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, inspect, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.conversation import Event, Run
from app.models.design import Design
from app.models.project import Project
from app.services import compatibility
from app.services import workflow_manager as manager
from app.services.knowledge_base import _load_reference_kb
from app.services.llm_provider import get_llm_provider

database = Depends(get_db)
router = APIRouter(tags=["conversations"])


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=12000)
    request_id: str = Field(min_length=1, max_length=80)


class RenameConversation(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=255)


class MoveConversation(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    project_id: str | None = Field(default=None, max_length=36)


class CreateConversation(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(default="New chat", min_length=1, max_length=255)
    project_id: str | None = Field(default=None, max_length=36)
    circuit_type: str = Field(default="analog", min_length=1, max_length=100)


@router.post("/conversations", status_code=201)
def create_conversation(payload: CreateConversation, db: Session = database):
    if payload.project_id is not None:
        project = db.get(Project, payload.project_id)
        if not project:
            raise HTTPException(404, "Project not found.")
    design = Design(
        project_id=payload.project_id,
        design_name=payload.name,
        circuit_type=payload.circuit_type,
    )
    db.add(design)
    db.commit()
    db.refresh(design)
    return {
        "id": design.id,
        "projectId": design.project_id,
        "name": design.design_name,
        "messages": [],
    }


@router.get("/conversations")
def conversations(q: str | None = None, db: Session = database):
    query = (
        db.query(Design.id, Design.project_id, Design.design_name)
        .join(Event, Event.conversation_id == Design.id)
        .filter(Event.message.isnot(None))
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            (Design.design_name.ilike(term)) | (Event.message.ilike(term))
        )
    rows = query.group_by(Design.id, Design.project_id, Design.design_name).order_by(
        func.max(Event.id).desc()
    )
    return [{"id": cid, "projectId": pid, "name": name} for cid, pid, name in rows]


@router.patch("/conversations/{cid}")
def rename_conversation(cid: str, payload: RenameConversation, db: Session = database):
    d = db.get(Design, cid)
    if not d:
        raise HTTPException(404, "Conversation not found.")
    d.design_name = payload.name
    db.commit()
    return {"id": d.id, "projectId": d.project_id, "name": d.design_name}


@router.post("/conversations/{cid}/move")
def move_conversation(cid: str, payload: MoveConversation, db: Session = database):
    d = db.get(Design, cid)
    if not d:
        raise HTTPException(404, "Conversation not found.")
    if payload.project_id is None:
        if d.project_id is None:
            raise HTTPException(400, "Conversation is already standalone.")
        d.project_id = None
    else:
        p = db.get(Project, payload.project_id)
        if not p:
            raise HTTPException(404, "Target project not found.")
        if d.project_id == payload.project_id:
            raise HTTPException(400, "Conversation is already in this project.")
        d.project_id = payload.project_id
    db.commit()
    return {"id": d.id, "projectId": d.project_id, "name": d.design_name}


@router.delete("/conversations/{cid}")
def delete_conversation(cid: str, db: Session = database):
    d = db.get(Design, cid)
    if not d:
        raise HTTPException(404, "Conversation not found.")
    db.query(Event).filter(Event.conversation_id == cid).delete(synchronize_session=False)
    db.query(Run).filter(Run.conversation_id == cid).delete(synchronize_session=False)
    db.delete(d)
    db.commit()
    return {"deleted": cid}


@router.get("/conversations/{cid}/messages")
def messages(cid: str, db: Session = database):
    with manager.LOCK:
        d = db.get(Design, cid)
        if not d:
            raise HTTPException(404, "Conversation not found.")
        return manager.history(db, d)


@router.post("/conversations/{cid}/messages")
def submit(cid: str, payload: Message, db: Session = database):
    return manager.submit(db, cid, payload.text, payload.request_id)


def get_run(db, rid):
    row = db.get(Run, rid)
    if not row:
        raise HTTPException(404, "Run not found.")
    return row


@router.get("/workflows/{rid}")
def workflow(rid: str, db: Session = database):
    return manager.snapshot(get_run(db, rid))


@router.post("/workflows/{rid}/{action}")
def control(rid: str, action: str, db: Session = database):
    if action not in {"retry", "cancel", "resume", "approve", "generic"}:
        raise HTTPException(404, "Unknown workflow action.")
    cid = get_run(db, rid).conversation_id
    db.rollback()
    return manager.submit(
        db,
        cid,
        "Continue with generic simulation" if action == "generic" else action,
        f"{rid}:{action}",
        rid,
    )


@router.get("/workflows/{rid}/events")
def events(
    rid: str,
    after: int = 0,
    last_event_id: int = Header(0),
    db: Session = database,
):
    get_run(db, rid)
    engine = db.get_bind()
    db.rollback()

    def stream(cursor):
        while True:
            with Session(engine) as session:
                run = session.get(Run, rid)
                if not run:
                    return
                complete = run.status not in manager.LIVE
                rows = (
                    session.query(Event)
                    .filter(Event.run_id == rid, Event.id > cursor)
                    .order_by(Event.id)
                    .all()
                )
            for item in rows:
                cursor = item.id
                yield f"id: {cursor}\ndata: {json.dumps(dict(item.data, event_id=cursor))}\n\n"
            if complete:
                return
            if not rows:
                yield ": heartbeat\n\n"
            time.sleep(0.35)

    return StreamingResponse(
        stream(max(after, last_event_id)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/pdk/status")
def pdk():
    return compatibility.status()


@router.post("/pdk/smoke-test")
def pdk_smoke_test(corner: str = "tt"):
    return compatibility.smoke_test(corner)


@lru_cache
def commit():
    try:
        return (
            subprocess.check_output(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=Path(__file__).parent,
                timeout=2,
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .strip()
        )
    except (OSError, subprocess.SubprocessError):
        return None


@router.get("/diagnostics")
def diagnostics(db: Session = database):
    kb = _load_reference_kb()
    schema = (
        db.scalar(text("SELECT version_num FROM alembic_version"))
        if inspect(db.get_bind()).has_table("alembic_version")
        else None
    )
    provider = get_llm_provider()
    return dict(
        version=settings.APP_VERSION,
        commit=commit(),
        mode=settings.ENVIRONMENT,
        schema=schema,
        kb_records=len(kb),
        kb_fingerprint=hashlib.sha256(
            json.dumps(kb, sort_keys=True).encode()
        ).hexdigest()[:16],
        llm_provider="openai-compatible" if provider else None,
        model=settings.LLM_MODEL,
        llm_configured=bool(provider and provider.is_configured()),
        embedding="None · deterministic ranking",
        **compatibility.status(),
    )
