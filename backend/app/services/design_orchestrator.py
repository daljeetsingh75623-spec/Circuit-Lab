from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.agents.architecture import ArchitectureAgent
from app.agents.base import AgentInput
from app.agents.requirements import RequirementsAnalysisAgent
from app.agents.schematic import SchematicAgent
from app.agents.simulation import SimulationAgent
from app.agents.sizing import DeviceSizingAgent
from app.agents.verification import VerificationAgent
from app.models.agent_run import AgentRun
from app.models.design import Design
from app.schemas.agent import AgentRunStatus, AgentType
from app.schemas.workflow import (
    EngineeringReport,
    WorkflowStageName,
    WorkflowStageState,
    WorkflowState,
)

STAGE_ORDER: list[WorkflowStageName] = [
    "requirements",
    "architecture",
    "schematic",
    "sizing",
    "simulation",
    "verification",
]


def _default_stages() -> list[WorkflowStageState]:
    return [
        WorkflowStageState(stage=s, agent_type=s, status="pending")
        for s in STAGE_ORDER
    ]


def get_or_init_workflow(design: Design) -> WorkflowState:
    """Return persisted WorkflowState or initialize a fresh 6-stage state."""
    if design.workflow_json:
        return WorkflowState.model_validate(design.workflow_json)
    return WorkflowState(
        design_id=design.id,
        current_stage="requirements",
        lifecycle_state=design.status or "draft",
        stages=_default_stages(),
        history=[],
        updated_at=datetime.now(timezone.utc),
    )


def _save_workflow(design: Design, wf: WorkflowState, db: Session) -> WorkflowState:
    wf.updated_at = datetime.now(timezone.utc)
    design.workflow_json = wf.model_dump(mode="json")
    design.status = wf.lifecycle_state
    db.commit()
    db.refresh(design)
    return wf


def _record_history(wf: WorkflowState, action: str, stage: str, detail: str = "") -> None:
    wf.history.append(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "stage": stage,
            "detail": detail,
        }
    )


def mark_downstream_stale(wf: WorkflowState, changed_stage: WorkflowStageName) -> None:
    """Mark all stages after changed_stage as stale if they had already run."""
    idx = STAGE_ORDER.index(changed_stage)
    for st in wf.stages[idx + 1 :]:
        if st.status != "pending":
            st.stale = True
            st.approved = False
            st.status = "stale"


def _run_agent_stage(
    design: Design,
    stage: WorkflowStageName,
    agent_type: AgentType,
    agent_obj: Any,
    parameters: dict[str, Any],
    db: Session,
) -> tuple[dict[str, Any], str]:
    run = AgentRun(
        project_id=design.project_id,
        design_id=design.id,
        agent_type=agent_type.value,
        status=AgentRunStatus.RUNNING.value,
        input_json=parameters,
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        output = agent_obj.run(
            AgentInput(
                project_id=design.project_id,
                design_id=design.id,
                parameters=parameters,
            )
        )
        run.status = AgentRunStatus.COMPLETED.value
        run.output_json = output.data
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
        return output.data, run.id
    except Exception as exc:
        run.status = AgentRunStatus.FAILED.value
        run.error_message = str(exc)
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise


def start_workflow(
    design: Design,
    prompt: str,
    db: Session,
    pdk_name: Optional[str] = None,
    process_node: Optional[str] = None,
    use_llm: bool = True,
) -> WorkflowState:
    """Start the 6-stage workflow by running Stage 1 (Requirements Analysis)."""
    wf = get_or_init_workflow(design)
    req_stage = wf.stages[0]
    req_stage.status = "running"

    try:
        data, run_id = _run_agent_stage(
            design,
            "requirements",
            AgentType.REQUIREMENTS,
            RequirementsAnalysisAgent(),
            {
                "prompt": prompt,
                "pdk_name": pdk_name,
                "process_node": process_node,
                "use_llm": use_llm,
            },
            db,
        )
        design.requirements_json = data
        req_stage.status = "review"
        req_stage.revision += 1
        req_stage.approved = False
        req_stage.stale = False
        req_stage.artifact_ref = f"/api/designs/{design.id}/requirements"
        req_stage.latest_run_id = run_id
        req_stage.updated_at = datetime.now(timezone.utc)
        wf.current_stage = "requirements"
        wf.lifecycle_state = "requirements_review"
        mark_downstream_stale(wf, "requirements")
        _record_history(wf, "start", "requirements", "Requirements analyzed")
    except Exception as exc:
        req_stage.status = "failed"
        req_stage.error = str(exc)
        wf.lifecycle_state = "failed"
        _record_history(wf, "error", "requirements", str(exc))

    return _save_workflow(design, wf, db)


def approve_stage(
    design: Design,
    stage: Optional[WorkflowStageName],
    db: Session,
) -> WorkflowState:
    """Approve the specified (or current) stage."""
    wf = get_or_init_workflow(design)
    target_name = stage or wf.current_stage
    idx = STAGE_ORDER.index(target_name)
    st = wf.stages[idx]

    if st.status in ("pending", "failed", "blocked"):
        raise ValueError(f"Cannot approve stage '{target_name}' in status '{st.status}'.")

    if target_name == "requirements" and design.requirements_json:
        design.requirements_json = {
            **design.requirements_json,
            "approved": True,
            "approved_at": datetime.now(timezone.utc).isoformat(),
        }
    elif target_name == "architecture" and design.architecture_json:
        design.architecture_json = {
            **design.architecture_json,
            "approved": True,
            "status": "approved",
            "approved_at": datetime.now(timezone.utc).isoformat(),
        }
    elif target_name == "schematic" and design.schematic_json:
        val = design.schematic_json.get("validation") or {}
        if not val.get("valid", False):
            raise ValueError("Cannot approve schematic with ERC errors.")
        design.schematic_json = {
            **design.schematic_json,
            "approved": True,
            "status": "approved",
            "approved_at": datetime.now(timezone.utc).isoformat(),
        }

    st.approved = True
    st.status = "approved"
    st.stale = False
    st.updated_at = datetime.now(timezone.utc)
    wf.lifecycle_state = f"{target_name}_approved"
    if idx + 1 < len(STAGE_ORDER):
        wf.current_stage = STAGE_ORDER[idx + 1]
    _record_history(wf, "approve", target_name)
    return _save_workflow(design, wf, db)


def reject_stage(
    design: Design,
    stage: Optional[WorkflowStageName],
    notes: Optional[str],
    db: Session,
) -> WorkflowState:
    """Reject a stage and mark it for revision."""
    wf = get_or_init_workflow(design)
    target_name = stage or wf.current_stage
    st = wf.stages[STAGE_ORDER.index(target_name)]
    st.approved = False
    st.status = "review"
    st.error = notes
    wf.lifecycle_state = f"{target_name}_review"
    _record_history(wf, "reject", target_name, notes or "")
    return _save_workflow(design, wf, db)


def advance_workflow(design: Design, db: Session) -> WorkflowState:
    """Execute the next eligible stage in dependency order."""
    wf = get_or_init_workflow(design)
    stage = wf.current_stage
    idx = STAGE_ORDER.index(stage)
    st = wf.stages[idx]

    # Enforce upstream approval
    if idx > 0:
        prev = wf.stages[idx - 1]
        if not prev.approved and prev.stage in ("requirements", "architecture", "schematic"):
            raise ValueError(
                f"Upstream stage '{prev.stage}' must be approved before running '{stage}'."
            )

    st.status = "running"
    st.error = None
    try:
        if stage == "architecture":
            data, run_id = _run_agent_stage(
                design,
                stage,
                AgentType.ARCHITECTURE,
                ArchitectureAgent(),
                {"requirements": design.requirements_json, "use_llm": False},
                db,
            )
            design.architecture_json = data
            st.status = "review"
            st.artifact_ref = f"/api/designs/{design.id}/architecture"
            wf.lifecycle_state = "architecture_review"

        elif stage == "schematic":
            data, run_id = _run_agent_stage(
                design,
                stage,
                AgentType.SCHEMATIC,
                SchematicAgent(),
                {
                    "architecture": design.architecture_json,
                    "requirements": design.requirements_json,
                },
                db,
            )
            design.schematic_json = data
            st.status = "review"
            st.artifact_ref = f"/api/designs/{design.id}/schematic"
            wf.lifecycle_state = "schematic_review"

        elif stage == "sizing":
            data, run_id = _run_agent_stage(
                design,
                stage,
                AgentType.SIZING,
                DeviceSizingAgent(),
                {
                    "schematic": design.schematic_json,
                    "requirements": design.requirements_json,
                },
                db,
            )
            design.sizing_json = data
            st.status = "review"
            st.artifact_ref = f"/api/designs/{design.id}/sizing"
            wf.lifecycle_state = "sizing_review"

        elif stage == "simulation":
            data, run_id = _run_agent_stage(
                design,
                stage,
                AgentType.SIMULATION,
                SimulationAgent(),
                {"schematic": design.schematic_json},
                db,
            )
            design.simulation_json = data
            st.status = "completed" if data.get("status") == "completed" else "blocked"
            st.artifact_ref = f"/api/designs/{design.id}/simulation"
            wf.lifecycle_state = f"simulation_{data.get('status')}"
            if idx + 1 < len(STAGE_ORDER):
                wf.current_stage = STAGE_ORDER[idx + 1]

        elif stage == "verification":
            data, run_id = _run_agent_stage(
                design,
                stage,
                AgentType.VERIFICATION,
                VerificationAgent(),
                {
                    "schematic": design.schematic_json,
                    "sizing": design.sizing_json,
                    "simulation": design.simulation_json,
                },
                db,
            )
            design.verification_json = data
            st.status = "completed" if data.get("signoff_ready") else "blocked"
            st.artifact_ref = f"/api/designs/{design.id}/verification"
            wf.lifecycle_state = (
                "completed" if data.get("signoff_ready") else "verification_review"
            )
        else:
            raise ValueError("Use start_workflow to run 'requirements'.")

        st.revision += 1
        st.stale = False
        st.latest_run_id = run_id
        st.updated_at = datetime.now(timezone.utc)
        _record_history(wf, "execute", stage, f"Completed with status {st.status}")

    except ValueError:
        raise
    except Exception as exc:
        st.status = "failed"
        st.error = str(exc)
        wf.lifecycle_state = "failed"
        _record_history(wf, "error", stage, str(exc))

    return _save_workflow(design, wf, db)


def build_engineering_report(design: Design) -> EngineeringReport:
    """Build a consolidated engineering report from persisted design artifacts."""
    wf = get_or_init_workflow(design)
    return EngineeringReport(
        design_id=design.id,
        design_name=design.design_name,
        lifecycle_state=wf.lifecycle_state,
        stages=wf.stages,
        requirements_summary=design.requirements_json,
        architecture_summary=design.architecture_json,
        schematic_summary=design.schematic_json,
        sizing_summary=design.sizing_json,
        simulation_summary=design.simulation_json,
        verification_summary=design.verification_json,
        generated_at=datetime.now(timezone.utc),
    )
