"""Revision-scoped jobs backed by existing agent runs and conversation events."""

import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.agent_run import AgentRun
from app.models.conversation import Run
from app.models.design import Design
from app.services import workflow_manager
from app.services.electrical_measurements import analyze, verify
from app.services.optimization_engine import revision_proposal
from app.services.revision_testbench import (
    PLOTS,
    STRATEGIES,
    Conditions,
    deck,
    model_config,
    validate_graph,
)
from app.services.spice_parser import read_raw
from app.services.spice_runner import run_batch, simulator_info
from app.services.workflow_manager import emit

POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ngspice")
TERMINAL = {"COMPLETED", "CANCELLED", "FAILED"}


def folder(job):
    return Path(job.input_json["artifact_dir"])


def summary(job):
    return dict(
        id=job.id,
        revision_id=job.input_json["revision_id"],
        revision=job.input_json["revision"],
        design_id=job.design_id,
        status=job.status,
        error=job.error_message,
        settings=job.input_json["conditions"],
        started_at=job.started_at,
        completed_at=job.completed_at,
        **(job.output_json or {}),
    )


class Stopped(Exception):
    pass


def transition(db, job, status, message, **result):
    values = dict(
        status=status,
        output_json={
            **(job.output_json or {}),
            **result,
            "events": [*(job.output_json or {}).get("events", []), message],
        },
    )
    if status in TERMINAL:
        values["completed_at"] = datetime.now(timezone.utc)
    if status == "FAILED":
        values["error_message"] = message
    changed = db.execute(
        update(AgentRun)
        .where(AgentRun.id == job.id, AgentRun.status.not_in(TERMINAL))
        .values(**values)
    )
    if not changed.rowcount:
        db.rollback()
        raise Stopped()
    revision = db.get(Run, job.input_json["revision_id"])
    emit(
        db,
        job.design,
        revision,
        "simulation_status",
        message,
        simulation_id=job.id,
        status=status,
    )
    db.commit()


def check_job_active(db, job):
    db.refresh(job)
    if job.status in TERMINAL:
        raise Stopped()
    db.rollback()


def execute(engine, run_id):
    with Session(engine) as db:
        job = db.get(AgentRun, run_id)
        start = monotonic()
        try:
            revision = db.get(Run, job.input_json["revision_id"])
            graph = revision.data["stages"][3]["output"]
            spec = revision.data["spec"]
            cfg = Conditions(**job.input_json["conditions"])
            work = folder(job)
            work.mkdir(parents=True, exist_ok=False)
            transition(
                db,
                job,
                "VALIDATING_NETLIST",
                "Validating approved connectivity and component values.",
            )
            validate_graph(graph, spec)
            (work / "approved.cir").write_text(graph["netlist"], encoding="utf8")
            transition(
                db,
                job,
                "CHECKING_MODELS",
                "Checking device models and Ngspice installation.",
            )
            info = simulator_info()
            if not info["available"]:
                raise ValueError(
                    "Ngspice unavailable. Set NGSPICE_PATH to a working batch executable."
                )
            model = model_config(graph, spec, cfg)
            if model["library"]:
                from app.services.circuit_graph import SKY
                from app.services.compatibility import validate

                reverse = {value: key for key, value in SKY.items()}
                devices = [
                    {**d, "model": reverse[d["model"]]} if d.get("model") else d
                    for d in graph["devices"]
                ]
                probe = validate(
                    {
                        **spec,
                        "generic": False,
                        "pdk": graph["technology"],
                        "corners": [model["corner"]],
                    },
                    {
                        **graph,
                        "devices": devices,
                        "temperature_C": model["temperature_C"],
                    },
                    ensure_active=lambda: check_job_active(db, job),
                )
                if probe["status"] != "COMPLETED":
                    raise ValueError(
                        probe["summary"]
                        + " "
                        + " ".join(
                            c["explanation"]
                            for c in probe["checks"]
                            if c["status"] in ("FAIL", "NOT_VERIFIED")
                        )
                    )
            kind = graph["topology"]
            analyses = (
                cfg.analyses
                or STRATEGIES.get(kind)
                or [
                    next(
                        (
                            k
                            for k in PLOTS
                            if any(l.startswith("." + k + " ") for l in graph["plan"])
                        ),
                        "op",
                    )
                ]
            )
            if not cfg.analyses:
                requested = [k for k in PLOTS if any(l.split()[0].lower()=="."+k for l in graph["plan"])]
                analyses = list(dict.fromkeys([*analyses,*requested,*spec.get("requested_analyses",[])]))
            groups, metrics, warnings, points, artifacts = [], {}, [], {}, []
            warnings.extend(graph.get("warnings", []))
            for analysis in dict.fromkeys(analyses):
                transition(
                    db,
                    job,
                    "PREPARING_TESTBENCH",
                    f"Preparing {analysis} testbench.",
                    model=model,
                    ngspice_version=info["version"],
                )
                for factor in [1, 4]:
                    directory = work / (
                        analysis if factor == 1 else analysis + "-extended"
                    )
                    directory.mkdir()
                    content = deck(graph, spec, cfg, model, analysis, factor)
                    executed = content.encode()
                    (directory / "circuit.cir").write_bytes(executed)
                    artifacts.append(
                        dict(
                            analysis=analysis,
                            directory=directory.name,
                            netlist_hash=hashlib.sha256(executed).hexdigest(),
                            directives=[
                                l
                                for l in content.splitlines()
                                if l.startswith(
                                    (".tran", ".op", ".dc", ".ac", ".noise", ".ic")
                                )
                            ],
                        )
                    )
                    transition(
                        db,
                        job,
                        "RUNNING_NGSPICE",
                        f"Running Ngspice {directory.name}.",
                        artifacts=artifacts,
                    )
                    remaining = settings.NGSPICE_TIMEOUT_SECONDS - (monotonic() - start)
                    if remaining <= 0:
                        raise ValueError("Ngspice run exceeded its configured timeout.")
                    raw = run_batch(
                        info["path"],
                        directory,
                        remaining,
                        lambda: check_job_active(db, job),
                    )
                    transition(
                        db,
                        job,
                        "PARSING_RESULTS",
                        f"Extracting numerical results from {directory.name}.",
                    )
                    data = read_raw(raw, PLOTS[analysis])
                    with (directory / "waveforms.csv").open(
                        "w", newline="", encoding="utf8"
                    ) as stream:
                        writer = csv.writer(stream)
                        writer.writerow(data)
                        writer.writerows(zip(*data.values()))
                    if analysis == "tran":
                        command = next(
                            line
                            for line in content.splitlines()
                            if line.startswith(".tran ")
                        )
                        requested_stop = float(command.split()[2])
                        if data["time"][-1] < requested_stop * (1 - 1e-7):
                            raise ValueError(
                                "Transient analysis ended before the requested stop time."
                            )
                    m, w, g, op = analyze(kind, analysis, data, graph, spec, cfg)
                    if (
                        kind == "Ring Oscillator"
                        and analysis == "tran"
                        and w
                        and factor == 1
                        and not cfg.stop_s
                    ):
                        continue
                    metrics.update(m)
                    warnings.extend(w)
                    warnings.extend(
                        l.strip()
                        for l in (directory / "simulation.log")
                        .read_text(errors="replace")
                        .splitlines()
                        if "warning" in l.lower()
                    )
                    groups.extend(g)
                    points.update(op)
                    break
            transition(
                db,
                job,
                "VERIFYING_TARGETS",
                "Comparing measured values with engineer requirements.",
            )
            checks = verify(spec, metrics, job.id)
            transition(
                db, job, "GENERATING_REPORT", "Generating pre-layout electrical report."
            )
            report = dict(
                proposal=revision_proposal(graph, spec, checks),
                metrics=metrics,
                operating_point=points,
                verification=checks,
                warnings=warnings,
                conclusion=next(
                    (
                        s
                        for s in ["FAIL", "NOT_MEASURED", "PASS"]
                        if any(c["status"] == s for c in checks)
                    ),
                    "NO_TARGET",
                ),
            )
            (work / "waveforms.json").write_text(
                json.dumps(groups, allow_nan=False), encoding="utf8"
            )
            transition(
                db,
                job,
                "COMPLETED",
                "Ngspice simulation completed.",
                duration_s=monotonic() - start,
                **report,
            )
        except Stopped:
            pass
        except Exception as error:
            db.rollback()
            try:
                transition(db, job, "FAILED", str(error) or type(error).__name__)
            except Stopped:
                pass


def recover_simulations(engine):
    with Session(engine) as db:
        for job in (
            db.query(AgentRun)
            .filter(
                AgentRun.agent_type == "simulation", AgentRun.status.not_in(TERMINAL)
            )
            .all()
        ):
            if (job.input_json or {}).get("revision_id"):
                transition(
                    db,
                    job,
                    "FAILED",
                    "Server restarted before the simulation finished. Run again.",
                )
        for job in db.query(AgentRun).filter_by(
            agent_type="simulation", status="COMPLETED"
        ):
            result = job.output_json or {}
            if (result.get("optimization") or {}).get("status") == "RUNNING":
                job.output_json = {
                    **result,
                    "optimization": {
                        **result["optimization"],
                        "status": "STOPPED",
                        "message": "Server restarted during revision optimization.",
                    },
                }
        db.commit()


optimization_pool = ThreadPoolExecutor(
    max_workers=1, thread_name_prefix="revision-optimization"
)


def enqueue(db, revision, payload):
    design = db.get(Design, revision.conversation_id)
    rid = revision.id
    sid = str(uuid4())
    job = AgentRun(
        id=sid,
        design_id=design.id,
        project_id=design.project_id,
        agent_type="simulation",
        status="QUEUED",
        started_at=datetime.now(timezone.utc),
        input_json=dict(
            revision_id=rid,
            revision=revision.revision,
            conditions=payload.model_dump(),
            artifact_dir=str(Path(settings.SIMULATION_OUTPUT_DIR).resolve() / sid),
        ),
    )
    db.add(job)
    db.commit()
    result = summary(job)
    POOL.submit(execute, db.get_bind(), sid)
    return result


def optimize_revisions(engine, sid, limit):
    with Session(engine) as db:
        original = db.get(AgentRun, sid)
        job = original
        comparisons = []
        try:
            for _ in range(limit):
                proposal = job.output_json.get("proposal")
                if not proposal:
                    break
                parent = job.input_json["revision_id"]
                result = workflow_manager.submit(
                    db, job.design_id, proposal["change"], str(uuid4()), parent
                )
                rid = result["run"]["id"]
                if rid == parent:
                    raise ValueError(
                        "The proposed parameter change did not create a new revision."
                    )
                deadline = monotonic() + 180
                while True:
                    db.expire_all()
                    revision = db.get(Run, rid)
                    if revision.status not in workflow_manager.LIVE:
                        break
                    if monotonic() > deadline:
                        raise ValueError("Timed out waiting for revision validation.")
                    db.rollback()
                    sleep(0.2)
                if revision.status != "COMPLETED":
                    raise ValueError(
                        f"Revision {revision.revision} requires engineer review: {revision.status}."
                    )
                workflow_manager.submit(db, job.design_id, "approve", str(uuid4()), rid)
                new = enqueue(db, revision, Conditions(**job.input_json["conditions"]))
                while True:
                    db.expire_all()
                    child = db.get(AgentRun, new["id"])
                    if child.status in TERMINAL:
                        break
                    db.rollback()
                    sleep(0.2)
                comparisons.append(
                    dict(
                        revision_id=rid,
                        simulation_id=child.id,
                        status=child.status,
                        change=proposal["change"],
                        before=job.output_json.get("metrics"),
                        after=(child.output_json or {}).get("metrics"),
                        conclusion=(child.output_json or {}).get("conclusion"),
                    )
                )
                if child.status != "COMPLETED":
                    raise ValueError(child.error_message or child.status)
                job = child
            state = "FINISHED"
            message = (
                "Optimization finished after "
                + str(len(comparisons))
                + " measured revision comparison(s)."
            )
        except Exception as exc:
            db.rollback()
            state = "STOPPED"
            message = str(exc)
        original = db.get(AgentRun, sid)
        original.output_json = {
            **original.output_json,
            "optimization": {
                "status": state,
                "message": message,
                "comparisons": comparisons,
            },
        }
        emit(
            db,
            original.design,
            db.get(Run, original.input_json["revision_id"]),
            "simulation_optimization",
            message,
            simulation_id=sid,
        )
        db.commit()
