"""Single-worker coordinator. Checkpoints and message snapshots commit together."""

import logging
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime
from functools import lru_cache
from threading import RLock

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.conversation import Event, Run
from app.models.design import Design
from app.services import compatibility, specification
from app.services.circuit_graph import SKY, build, render
from app.services.llm_provider import get_llm_provider

logger = logging.getLogger(__name__)
POOL = ThreadPoolExecutor(max_workers=4)
LOCK = RLock()
LIVE = {"QUEUED", "IN_PROGRESS"}
DONE = {"COMPLETED", "SKIPPED"}
STAGES = ["Requirements", "Research & IP", "PDK Compatibility", "Architecture"]
OPS = [
    "Validating electrical specifications",
    "Searching and ranking references",
    "Checking process and device models",
    "Generating connectivity and SPICE deck",
]


def now():
    return datetime.now(UTC).isoformat()


def uid():
    return str(uuid.uuid4())


def latest(db, cid):
    return (
        db.query(Run)
        .filter_by(conversation_id=cid)
        .order_by(Run.revision.desc())
        .first()
    )


def snapshot(r):
    return (
        dict(
            **r.data,
            id=r.id,
            status=r.status,
            revision=r.revision,
            conversation_id=r.conversation_id,
        )
        if r
        else None
    )


def emit(
    db, d, r, event, text="", card=None, role="assistant", key=None, stage=None, **extra
):
    base = {
        "project_id": d.project_id,
        "conversation_id": d.id,
        "workflow_run_id": r.id if r else None,
        "revision": r.revision if r else 0,
        "stage": stage,
        "created_at": now(),
    }
    message = (
        dict(**base, message_id=uid(), role=role, text=text, card=deepcopy(card))
        if text
        else None
    )
    db.add(
        Event(
            conversation_id=d.id,
            run_id=base["workflow_run_id"],
            request_id=key,
            data=dict(**base, type=event, **extra),
            message=message,
        )
    )


def history(db, d):
    events = db.query(Event).filter_by(conversation_id=d.id)
    cursor = events.with_entities(Event.id).order_by(Event.id.desc()).first()
    messages = (
        events.with_entities(Event.message)
        .filter(Event.message.isnot(None))
        .order_by(Event.id)
    )
    return {
        "id": d.id,
        "name": d.design_name,
        "projectId": d.project_id,
        "saved_review": {
            "requirements": d.requirements_json,
            "architecture": d.architecture_json,
            "schematic": d.schematic_json,
            "simulation": d.simulation_json,
            "verification": d.verification_json,
        }
        if d.requirements_json
        else None,
        "run": snapshot(latest(db, d.id)),
        "messages": [m for (m,) in messages],
        "cursor": cursor[0] if cursor else 0,
    }


def finish(stage, status, text):
    end = now()
    start = stage["started_at"]
    stage.update(
        status=status,
        operation=text,
        completed_at=end,
        duration_ms=round(
            (
                datetime.fromisoformat(end) - datetime.fromisoformat(start)
            ).total_seconds()
            * 1000,
            2,
        )
        if start
        else 0,
    )


def cancel(db, d, r, reason):
    data = deepcopy(r.data)
    for stage in data["stages"]:
        if stage["status"] not in DONE:
            finish(stage, "CANCELLED", reason)
            stage["actions"] = []
    r.data = dict(data, actions=["resume"])
    r.status = "CANCELLED"
    emit(db, d, r, "workflow_cancelled", reason)


def intent(text):
    t = text.lower().strip(" .!")
    if t in {"cancel", "stop", "cancel workflow"}:
        return "cancel"
    if t in {"approve", "approve architecture", "approve design"}:
        return "approve"
    if t in {
        "retry",
        "retry validation",
        "resume",
        "continue",
        "continue validation",
        "generate architecture",
    } or re.fullmatch("proceed to stage [1-4]", t):
        return "retry" if "retry" in t else "resume"
    if re.match(
        r"^(?:can|could|would) you (?:design|build|update|change|set|use|create)\b", t
    ):
        return "update"
    if re.match(
        r"^(what|why|how|explain|hello|hi|help|when|which|describe|is|does)\b", t
    ) or t.endswith("?"):
        return "question"
    if re.search("correct|instead|actually", t):
        return "correction"
    if re.search("modify|change|replace", t):
        return "modification"
    return "update"


def answer(prompt, spec):
    t = prompt.lower()
    if (
        re.search(
            r"what (?:is|are) (?:my|our)|current (?:design|spec)|what is the (?:supply|load|target|frequency)",
            t,
        )
        and spec
    ):
        return "Current brief · " + ", ".join(
            f"{k} = {v['original']}" for k, v in spec["parameters"].items()
        )
    if "pdk" in t:
        return "A process design kit supplies foundry device models and process rules. Generic Level 1 models cannot establish process compatibility."
    if "ring oscillator" in t:
        return "An odd number of inverting stages forms a feedback loop. Frequency is approximately 1/(2N·td), where td is the mean stage delay."
    if re.match(r"hi\b|hello|help", t):
        return "Describe your circuit, supply and constraints. You can update individual parameters later."
    provider = get_llm_provider()
    if provider and provider.is_configured():
        result = provider.extract_json(
            "Answer the engineering question in JSON with a short string field answer. Never claim simulations or modify the design.",
            str({k: v for k, v in spec.items() if k != "parameters"}) + "\n" + prompt,
        )
        if result and isinstance(result.get("answer"), str):
            return result["answer"]
    return "I couldn't answer this question. Check the configured LLM connection or ask about the current brief."


def submit(db, cid, text, key, target=None):
    with LOCK:
        db.expire_all()
        d = db.get(Design, cid)
        if not d:
            raise HTTPException(404, "Conversation not found.")
        if db.query(Event).filter_by(conversation_id=cid, request_id=key).first():
            return history(db, d)
        old = latest(db, cid)
        if target and (not old or old.id != target):
            raise HTTPException(409, "A newer revision exists. Refresh this chat.")
        prior = old.data["spec"] if old else {}
        if not old and d.requirements_json:
            prior = specification.extract(d.requirements_json.get("raw_prompt") or "")
        action = intent(text)
        unavailable = (
            (not old and action in {"approve", "cancel", "retry", "resume"})
            or (old and action == "approve" and old.status != "COMPLETED")
            or (old and action == "cancel" and old.status in DONE)
        )
        if unavailable:
            if target:
                raise HTTPException(
                    409, "This action is unavailable for the current workflow."
                )
            emit(db, d, old, "message", text, role="user", key=key, intent=action)
            emit(
                db,
                d,
                old,
                "message",
                "Start a design first."
                if not old
                else "Review the current stage and its available actions before continuing.",
            )
            db.commit()
            return history(db, d)
        if action == "question":
            emit(db, d, old, "message", text, role="user", key=key, intent=action)
            db.commit()
            engine = db.get_bind()
            POOL.submit(reply, engine, cid, old.id if old else None, text, prior, key)
            return history(db, d)
        if action in ("approve", "cancel") or (
            action in ("retry", "resume") and old.status in LIVE | DONE
        ):
            emit(db, d, old, "message", text, role="user", key=key, intent=action)
            if action == "approve" and not old.data.get("approved_at"):
                old.data = dict(old.data, approved_at=now(), actions=["studio"])
                emit(
                    db,
                    d,
                    old,
                    "architecture_approved",
                    f"Architecture revision {old.revision} approved.",
                )
            elif action == "cancel" and old.status != "CANCELLED":
                cancel(db, d, old, "Cancelled by engineer. Resume to run again.")
            else:
                emit(
                    db,
                    d,
                    old,
                    "message",
                    "Review the current workflow and available actions.",
                )
            db.commit()
            return history(db, d)
        if (
            old
            and action in ("retry", "resume")
            and old.data["stages"][0]["status"] != "COMPLETED"
        ):
            prior = specification.extract(
                (d.requirements_json or {}).get("raw_prompt") or ""
            )
            for event in (
                db.query(Event).filter_by(conversation_id=cid).order_by(Event.id)
            ):
                message = event.message or {}
                if (
                    message.get("role") == "user"
                    and event.data.get("type") == "workflow_started"
                ):
                    prior = specification.extract(message["text"], prior)
        spec = specification.extract(text, prior)
        if old and action not in ("retry", "resume") and spec == prior:
            emit(db, d, old, "message", text, role="user", key=key)
            emit(
                db,
                d,
                old,
                "message",
                "This revision is already running."
                if old.status in LIVE
                else "I found no changed parameters. Specify the component, value and unit, or choose a workflow action.",
            )
            db.commit()
            return history(db, d)
        if old and old.status in LIVE:
            cancel(db, d, old, "Superseded by updated requirements.")
        rev = old.revision + 1 if old else 1
        rid = uid()
        changes = {
            k for k in spec.keys() | prior.keys() if spec.get(k) != prior.get(k)
        } - {"parameters"}
        if not old or "circuit_type" in changes:
            action = "new_design"
        elif changes and changes <= {"pdk", "generic"}:
            action = "pdk_selection"
        elif old.status == "WAITING_FOR_INPUT" and action == "update":
            action = "clarification"
        stages = []
        for i, name in enumerate(STAGES):
            state = (
                "QUEUED"
                if not i
                else "REQUIRES_REVALIDATION"
                if old and old.data["stages"][i]["status"] in DONE
                else "NOT_STARTED"
            )
            stages.append(
                {
                    "id": i + 1,
                    "name": name,
                    "project_id": d.project_id,
                    "conversation_id": cid,
                    "workflow_run_id": rid,
                    "revision": rev,
                    "status": state,
                    "operation": "",
                    "started_at": None,
                    "completed_at": None,
                    "duration_ms": None,
                    "input": None,
                    "output": None,
                    "validation": [],
                    "error": None,
                    "missing": [],
                    "actions": [],
                }
            )
        if (
            old
            and changes <= {"pdk", "generic"}
            and old.data["stages"][1]["status"] == "COMPLETED"
        ):
            stages[1]["input"] = {"reuse_revision": old.revision}
            stages[1]["output"] = old.data["stages"][1]["output"]
        run = Run(
            id=rid,
            conversation_id=cid,
            revision=rev,
            status="QUEUED",
            data={
                "project_id": d.project_id,
                "spec": spec,
                "stages": stages,
                "actions": ["cancel"],
                "intent": action,
            },
        )
        db.add(run)
        emit(db, d, run, "workflow_started", text, role="user", key=key, intent=action)
        emit(db, d, run, "stage_queued", stage=1)
        db.commit()
        POOL.submit(execute, db.get_bind(), rid)
        return history(db, d)


def reply(engine, cid, rid, text, spec, key):
    try:
        result = answer(text, spec)
    except Exception:
        logger.exception("Technical reply failed for conversation %s", cid)
        result = (
            "Technical assistant unavailable. Check the LLM configuration and retry."
        )
    with LOCK, Session(engine) as db:
        d = db.get(Design, cid)
        if d:
            emit(
                db,
                d,
                db.get(Run, rid) if rid else None,
                "message",
                result,
                reply_to=key,
            )
            db.commit()


class Stopped(Exception):
    pass


def checkpoint(
    engine,
    rid,
    index,
    event,
    operation="",
    output=None,
    state=None,
    actions=None,
    validation=None,
    missing=None,
):
    with LOCK, Session(engine) as db:
        r = db.get(Run, rid)
        if not r or r.status not in LIVE:
            raise Stopped()
        d = db.get(Design, r.conversation_id)
        if not d:
            raise Stopped()
        data = deepcopy(r.data)
        st = data["stages"][index]
        if event == "stage_started":
            st.update(
                started_at=now(),
                status="IN_PROGRESS",
                input=st["input"]
                or {"spec": data["spec"], "dependencies": list(range(1, index + 1))},
                validation=[],
            )
            r.status = "IN_PROGRESS"
        if isinstance(operation, dict):
            st["validation"].append(operation)
            operation = operation["explanation"]
        st["operation"] = operation
        if state:
            finish(st, state, operation)
            st.update(
                output=output,
                actions=actions or [],
                missing=missing or [],
                validation=validation or st["validation"],
                error=operation if state == "FAILED" else None,
            )
            emit(db, d, r, event, operation, output, stage=index + 1, status=state)
            if state not in DONE or index == 3:
                r.status = state
                data["actions"] = actions or []
                if state == "COMPLETED":
                    emit(db, d, r, "artifact_created", stage=4)
                    emit(db, d, r, "workflow_completed")
            else:
                data["stages"][index + 1]["status"] = "QUEUED"
                emit(db, d, r, "stage_queued", stage=index + 2)
        else:
            emit(db, d, r, event, stage=index + 1, operation=operation)
        r.data = data
        db.commit()
        return data


def execute(engine, rid):
    i = 0
    try:
        with Session(engine) as db:
            run = db.get(Run, rid)
            start = next(
                j for j, x in enumerate(run.data["stages"]) if x["status"] not in DONE
            )
            cid = run.conversation_id
        for i in range(start, 4):
            data = checkpoint(engine, rid, i, "stage_started", OPS[i])
            s = data["spec"]
            stage = data["stages"][i]
            if i == 0:
                missing, errors = specification.validate(s)
                if missing or errors:
                    msg = (
                        " Please specify " + ", ".join(missing) + "."
                        if missing
                        else " Edit the requirements."
                    )
                    checkpoint(
                        engine,
                        rid,
                        i,
                        "input_required",
                        msg,
                        s,
                        "WAITING_FOR_INPUT",
                        ["edit", "retry"],
                        errors,
                        missing,
                    )
                    return
                out = s
                msg = "Design brief · " + s["circuit_type"]
            elif i == 1:
                reuse = stage["input"].get("reuse_revision")
                if reuse:
                    out = stage["output"]
                else:
                    with Session(engine) as db:
                        out = specification.rank(s, db, cid)
                msg = (f"Reused research from revision {reuse}. " if reuse else "") + (
                    "Reference selected · " + out[0]["asset"]["design_id"]
                    if out
                    else "No matching reference. Continuing with a new design."
                )
            elif i == 2:

                @lru_cache(maxsize=1)
                def candidate(spec=s, matches=data["stages"][1]["output"]):
                    return build(spec, matches)

                def progress(info):
                    checkpoint(
                        engine,
                        rid,
                        2,
                        "validation_result"
                        if isinstance(info, dict)
                        else "stage_progress",
                        info,
                    )

                def ensure_active():
                    with Session(engine) as session:
                        if (
                            session.query(Run.status).filter_by(id=rid).scalar()
                            not in LIVE
                        ):
                            raise Stopped()

                report = compatibility.validate(s, candidate, progress, ensure_active)
                state = report["status"]
                if state == "COMPLETED":
                    report["validated_graph"] = candidate()
                checkpoint(
                    engine,
                    rid,
                    i,
                    {
                        "FAILED": "stage_failed",
                        "WAITING_FOR_INPUT": "input_required",
                    }.get(state, "stage_completed"),
                    report["summary"],
                    report,
                    state,
                    report["actions"],
                    report["checks"],
                )
                if state not in DONE:
                    return
                continue
            else:
                report = data["stages"][2]["output"]
                graph = deepcopy(report.get("validated_graph")) or build(
                    s, data["stages"][1]["output"]
                )
                sky = report["status"] == "COMPLETED"
                library = (report.get("model_library") or compatibility.paths()[1].as_posix()) if sky else None
                netlist = render(
                    graph,
                    library,
                    s.get("corners", ["tt"])[0],
                )
                if sky:
                    for d in graph["devices"]:
                        if "model" in d:
                            d["model"] = SKY[d["model"]]
                out = dict(
                    **graph,
                    netlist=netlist,
                    model_library=library,
                    technology="SKY130A" if sky else "Generic / ideal",
                    supply_V=s.get("supply_V"),
                    summary=report["summary"],
                    warnings=[
                        c["explanation"]
                        for c in report["checks"]
                        if c["status"] == "WARNING"
                    ],
                    targets={k: v for k, v in s.items() if k != "parameters"},
                )
                msg = "Your circuit architecture is ready for review."
            checkpoint(
                engine,
                rid,
                i,
                "stage_completed",
                msg,
                out,
                "COMPLETED",
                ["edit", "approve"] if i == 3 else [],
            )
    except Stopped:
        return
    except Exception as exc:
        logger.exception("Workflow %s failed at %s", rid, i)
        msg = (
            str(exc)
            if type(exc) is ValueError
            and str(exc).startswith(
                (
                    "Template",
                    "Requested",
                    "This template",
                    "Invalid PDK",
                    "No supported",
                )
            )
            else "Stage failed. Check backend logs and retry."
        )
        try:
            checkpoint(
                engine, rid, i, "stage_failed", msg, None, "FAILED", ["edit", "retry"]
            )
        except Stopped:
            pass


def recover(engine):
    with Session(engine) as db:
        for (rid,) in db.query(Run.id).filter(Run.status.in_(LIVE)):
            POOL.submit(execute, engine, rid)
        # A crash can interrupt a technical answer after the user message commits.
        pending = {}
        for event in (
            db.query(Event)
            .filter(
                (Event.data["intent"].as_string() == "question")
                | Event.data["reply_to"].as_string().isnot(None)
            )
            .order_by(Event.id)
        ):
            if event.data.get("intent") == "question":
                pending[(event.conversation_id, event.request_id)] = event
            elif event.data.get("reply_to"):
                pending.pop((event.conversation_id, event.data["reply_to"]), None)
        for (cid, key), event in pending.items():
            run = db.get(Run, event.run_id) if event.run_id else None
            POOL.submit(
                reply,
                engine,
                cid,
                event.run_id,
                event.message["text"],
                run.data["spec"] if run else {},
                key,
            )
