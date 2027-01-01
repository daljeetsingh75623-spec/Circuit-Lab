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
from app.services import circuit_graph, compatibility, specification
from app.services.circuit_graph import SKY, build, render
from app.services.llm_provider import get_llm_provider
from app.services.requirements_conversation import run_requirements_turn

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


def _parse_scaled(val, unit_map):
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    import re as _re

    m = _re.search(r"(-?\d+(?:\.\d+)?)\s*([a-zA-Z]+)?", str(val).strip())
    if not m:
        return None
    num = float(m.group(1))
    u = (m.group(2) or "").lower()
    return num * unit_map.get(u, 1.0)


def spec_from_conversation(conv_reqs: dict) -> dict:
    """Single source of truth: map conversation state requirements to spec/UI fields."""
    v_map = {"mv": 1e-3, "v": 1.0}
    a_map = {"na": 1e-9, "ua": 1e-6, "ma": 1e-3, "a": 1.0}
    f_map = {"ff": 1e-15, "pf": 1e-12, "nf": 1e-9, "uf": 1e-6, "mf": 1e-3, "f": 1.0}
    hz_map = {"hz": 1.0, "khz": 1e3, "mhz": 1e6, "ghz": 1e9}

    ct_raw = str(conv_reqs.get("circuit_type") or "")
    ct_low = ct_raw.lower()
    ct_norm = "ctle" if "ctle" in ct_low else ("op-amp" if "op" in ct_low else ("LDO" if "ldo" in ct_low or "low-dropout" in ct_low else ct_raw))
    pdk_raw = conv_reqs.get("pdk_name")
    resolved = compatibility.resolve_pdk(pdk_raw) if pdk_raw else (None, True)
    pdk_id, is_generic = resolved if resolved is not None else (None, False)

    spec = {
        "circuit_type": ct_norm,
        "topology": "differential" if ("differential" in ct_low or conv_reqs.get("topology") == "differential") else None,
        "pdk": pdk_id,
        "generic": is_generic,
        "pdk_name": pdk_raw or "generic_level1",
        "pdk_choice": "generic" if is_generic else pdk_id,
        "parameters": {},
        "specifications": [],
    }
    field_map = [
        ("supply_voltage", "supply_V", v_map, "V"),
        ("output_voltage", "output_V", v_map, "V"),
        ("dropout_voltage", "dropout_V", v_map, "V"),
        ("load_current", "load_A", a_map, "A"),
        ("load_capacitance", "load_F", f_map, "F"),
        ("bandwidth_hz", "bandwidth_Hz", hz_map, "Hz"),
    ]
    for src_key, dst_key, umap, base_unit in field_map:
        raw_val = conv_reqs.get(src_key)
        parsed = _parse_scaled(raw_val, umap)
        if parsed is not None:
            spec[dst_key] = parsed
            spec["specifications"].append({
                "parameter": dst_key,
                "entered": str(raw_val),
                "normalized": f"{parsed:g} {base_unit}",
                "source": "user",
            })
    return spec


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
        action = intent(text)
        if not old and action == "chat":
            emit(db, d, old, "message", text, role="user", key=key, intent=action)
            emit(
                db,
                d,
                old,
                "assistant_reply",
                general(text) or "Ask a circuit design question or describe the circuit you want to design.",
                role="assistant",
            )
            db.commit()
            return history(db, d)
        req_state = (d.requirements_json or {}).get("conversation_state") or {}
        if not old or (old.data.get("stages") and old.data["stages"][0]["status"] != "COMPLETED"):
            if action not in {"approve", "cancel", "retry", "resume"}:
                emit(db, d, old, "message", text, role="user", key=key, intent=action)
                chat_hist = [
                    {"role": (e.data or {}).get("role", "user"), "text": e.message}
                    for e in db.query(Event).filter_by(conversation_id=cid).order_by(Event.id.asc()).all()
                    if e.message
                ]
                turn = run_requirements_turn(text, chat_hist, req_state)
                merged_spec = spec_from_conversation(turn["state"]["requirements"])
                d.requirements_json = {
                    **(d.requirements_json or {}),
                    **turn["state"]["requirements"],
                    "conversation_state": turn["state"],
                    "confirmed": turn["confirmed"],
                    "confirmation_status": "confirmed" if turn["confirmed"] else "pending confirmation",
                    "spec": merged_spec,
                }
                reply_text = turn["reply"]
                ct_upfront = (turn["state"].get("requirements") or {}).get("circuit_type")
                if ct_upfront and not circuit_graph.has_template(ct_upfront):
                    note = f"Note: '{ct_upfront}' does not have a built-in connectivity template yet, so Architecture will require a matching reference design."
                    if note not in reply_text:
                        reply_text = f"{reply_text}\n\n{note}"
                if not turn["confirmed"]:
                    emit(db, d, old, "assistant_reply", reply_text, role="assistant")
                    db.commit()
                    return history(db, d)
                emit(db, d, old, "assistant_reply", reply_text, role="assistant")
                already_emitted_user_msg = True
        else:
            already_emitted_user_msg = False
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
                from app.services import architecture_to_schematic

                stages_copy = deepcopy(old.data["stages"])
                arch_out = stages_copy[3]["output"] or {}
                if arch_out.get("architecture_proposal"):
                    converted = architecture_to_schematic.convert(
                        arch_out["architecture_proposal"],
                        old.data["spec"],
                        old.data["stages"][1]["output"] or [],
                        old.data["stages"][2]["output"] or {},
                    )
                    stages_copy[3]["output"] = {**arch_out, **converted}
                old.data = dict(old.data, stages=stages_copy, approved_at=now(), actions=["studio"])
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
        if (d.requirements_json or {}).get("confirmed") and (
            locals().get("already_emitted_user_msg") or action in ("retry", "resume")
        ):
            import re as _re
            from app.services.requirements_conversation import parse_voltage

            conv_reqs = (d.requirements_json.get("conversation_state") or {}).get("requirements") or d.requirements_json
            sources = (d.requirements_json.get("conversation_state") or {}).get("sources") or {}
            ct_raw = str(conv_reqs.get("circuit_type") or "")
            ct_norm = "ctle" if "ctle" in ct_raw.lower() else ("op-amp" if "op" in ct_raw.lower() else ct_raw.lower())
            pdk_raw = conv_reqs.get("pdk_name")
            resolved = compatibility.resolve_pdk(pdk_raw)
            if resolved is None:
                emit(
                    db,
                    d,
                    old,
                    "message",
                    f"Unknown PDK '{pdk_raw}'. Which supported PDK would you like to use: SKY130A or generic?",
                )
                db.commit()
                return history(db, d)
            pdk_id, is_generic = resolved
            spec = {
                "circuit_type": ct_norm,
                "topology": "differential" if ("differential" in ct_raw.lower() or conv_reqs.get("topology") == "differential") else None,
                "pdk": pdk_id,
                "generic": is_generic,
                "pdk_name": pdk_raw or "generic_level1",
                "pdk_choice": "generic" if is_generic else pdk_id,
                "parameters": {},
                "specifications": [],
            }
            v_sup = parse_voltage(conv_reqs.get("supply_voltage"))
            if v_sup is not None:
                spec["supply_V"] = v_sup
                spec["specifications"].append({
                    "parameter": "supply_V",
                    "entered": str(conv_reqs.get("supply_voltage")),
                    "normalized": f"{v_sup} V",
                    "source": sources.get("supply_voltage", "user"),
                })
            if conv_reqs.get("low_freq_gain_db") is not None:
                spec["low_freq_gain_dB"] = conv_reqs["low_freq_gain_db"]
                spec["specifications"].append({
                    "parameter": "low_freq_gain_dB",
                    "entered": str(conv_reqs["low_freq_gain_db"]),
                    "normalized": f"{conv_reqs['low_freq_gain_db']} dB",
                    "source": sources.get("low_freq_gain_db", "user"),
                })
            if conv_reqs.get("min_peaking_db") is not None:
                spec["min_peaking_dB"] = conv_reqs["min_peaking_db"]
                spec["specifications"].append({
                    "parameter": "min_peaking_dB",
                    "entered": str(conv_reqs["min_peaking_db"]),
                    "normalized": f"{conv_reqs['min_peaking_db']} dB",
                    "source": sources.get("min_peaking_db", "user"),
                })
            if conv_reqs.get("peak_freq_range") is not None:
                pfr = str(conv_reqs["peak_freq_range"])
                nums = [float(x) for x in _re.findall(r"\d+(?:\.\d+)?", pfr)]
                mult = 1e9 if "ghz" in pfr.lower() else (1e6 if "mhz" in pfr.lower() else 1.0)
                if len(nums) >= 2:
                    spec["peak_freq_min_Hz"] = nums[0] * mult
                    spec["peak_freq_max_Hz"] = nums[1] * mult
                    spec["specifications"].append({
                        "parameter": "peak_freq_min_Hz",
                        "entered": pfr,
                        "normalized": f"{spec['peak_freq_min_Hz']:.3g} Hz",
                        "source": sources.get("peak_freq_range", "user"),
                    })
                    spec["specifications"].append({
                        "parameter": "peak_freq_max_Hz",
                        "entered": pfr,
                        "normalized": f"{spec['peak_freq_max_Hz']:.3g} Hz",
                        "source": sources.get("peak_freq_range", "user"),
                    })
            handled = {"circuit_type", "topology", "pdk_name", "supply_voltage", "low_freq_gain_db", "min_peaking_db", "peak_freq_range"}
            for k, v in conv_reqs.items():
                if k not in handled and v not in (None, "", [], {}):
                    spec[k] = v
                    spec["specifications"].append({
                        "parameter": k,
                        "entered": str(v),
                        "normalized": str(v),
                        "source": sources.get(k, "user"),
                    })
            for row in spec["specifications"]:
                spec["parameters"][row["parameter"]] = {
                    "original": row["entered"],
                    "entered": row["entered"],
                    "normalized": row["normalized"],
                    "source": row["source"],
                }
        else:
            spec = specification.extract(text, prior)
            unknown_pdk = spec.pop("unknown_pdk", None)
            if unknown_pdk:
                if not locals().get("already_emitted_user_msg"):
                    emit(db, d, old, "message", text, role="user", key=key)
                emit(
                    db,
                    d,
                    old,
                    "message",
                    f"Unknown PDK '{unknown_pdk}'. Which supported PDK would you like to use: SKY130A or generic?",
                )
                db.commit()
                return history(db, d)
        if old and action not in ("retry", "resume") and spec == prior:
            if not locals().get("already_emitted_user_msg"):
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
        emit(
            db,
            d,
            run,
            "workflow_started",
            None if locals().get("already_emitted_user_msg") else text,
            role="user",
            key=None if locals().get("already_emitted_user_msg") else key,
            intent=action,
        )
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
                from app.schemas.requirements import RequirementsAnalysisResult
                from app.services import architecture_analyzer

                report = data["stages"][2]["output"]
                matches = data["stages"][1]["output"] or []
                sky = report["status"] == "COMPLETED"
                reqs = RequirementsAnalysisResult(
                    raw_prompt=s.get("circuit_type") or "Analog Circuit",
                    circuit_type=s.get("circuit_type") or "Analog Circuit",
                    supply_voltage=f"{s['supply_V']} V" if s.get("supply_V") is not None else None,
                    pdk_name="SKY130A" if sky else "generic",
                    topology=s.get("topology"),
                )
                proposal = architecture_analyzer.generate_architecture(reqs, use_llm=False)
                proposal_dict = proposal.model_dump(mode="json")
                out = {
                    "architecture_proposal": proposal_dict,
                    "topology": proposal_dict.get("topology_name") or proposal_dict.get("topology") or s.get("circuit_type"),
                    "blocks": [b["name"] for b in proposal_dict["blocks"]],
                    "connections": proposal_dict["connections"],
                    "signals": proposal_dict["signals"],
                    "ip_references": [m["asset"]["design_id"] for m in matches if m.get("asset")],
                    "pdk_compatibility": {
                        "status": report["status"],
                        "summary": report["summary"],
                        "technology": "SKY130A" if sky else "Generic / ideal",
                    },
                    "technology": "SKY130A" if sky else "Generic / ideal",
                    "supply_V": s.get("supply_V"),
                    "summary": report["summary"],
                    "warnings": [
                        c["explanation"]
                        for c in report["checks"]
                        if c["status"] == "WARNING"
                    ],
                    "targets": {k: v for k, v in s.items() if k != "parameters"},
                }
                msg = "Your circuit architecture proposal is ready for review."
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
