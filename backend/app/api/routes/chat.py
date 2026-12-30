from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.models.design import Design
from app.schemas.architecture import ArchitectureProposal
from app.schemas.requirements import RequirementsAnalysisResult
from app.schemas.chat import ChatRequest, ChatResponse, IPReuseDecision
from app.schemas.knowledge_base import EnrichedIPAsset, Sky130Library
from app.services.chat_assistant import handle_chat_message
from app.services.knowledge_base import get_ip_asset, search_knowledge_base, sky130_library
from app.services.pdk_validator import validate_pdk_compatibility

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat_endpoint(
    payload: ChatRequest, db: Session = Depends(get_db)
) -> ChatResponse:
    """Conversational assistant with intent classification and IP discovery."""
    return handle_chat_message(
        message=payload.message,
        db=db,
        design_id=payload.design_id,
        use_llm=payload.use_llm,
    )


@router.get("/knowledge-base/sky130", response_model=Sky130Library)
def get_sky130_rules() -> Sky130Library:
    """Return candidate mappings and model ranges separately from Level 1 results."""
    return sky130_library()


@router.get("/knowledge-base/search", response_model=IPReuseDecision)
def search_kb_endpoint(
    q: str = "", db: Session = Depends(get_db)
) -> IPReuseDecision:
    """Search persisted designs in the knowledge base for reusable IP."""
    return search_knowledge_base(db=db, query_text=q)


@router.get("/knowledge-base/assets/{design_id}", response_model=EnrichedIPAsset)
def get_kb_asset_endpoint(design_id: str) -> EnrichedIPAsset:
    """Retrieve a full enriched reference IP asset by ID."""
    asset = get_ip_asset(design_id)
    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Knowledge Base IP asset '{design_id}' not found.",
        )
    return asset


@router.get("/designs/{design_id}/chat-review")
def review_design(design_id: str, db: Session = Depends(get_db)) -> dict:
    """Recheck the saved brief and current IP matches before a Studio handoff."""
    design = db.get(Design, design_id)
    if not design:
        raise HTTPException(status_code=404, detail="Design not found.")
    if not design.requirements_json:
        return {"req": None, "ip": None, "arch": None, "ready": False}

    req = RequirementsAnalysisResult.model_validate(design.requirements_json)
    ip = search_knowledge_base(db, req, req.raw_prompt, exclude_design_id=design.id)
    pdk = req.pdk_validation
    compatible = bool(
        pdk and pdk.validation_status == "verified" and pdk.compatible is True
        and pdk.pdk_name and pdk.pdk_name == req.pdk_name
        and not (pdk.confirmed_incompatibilities or pdk.warnings or pdk.questions)
    )
    complete = bool(
        req.circuit_type and req.supply_voltage
        and not (req.missing_parameters or req.ambiguous_values or req.conflicting_requirements)
    )
    arch = (
        ArchitectureProposal.model_validate(design.architecture_json)
        if design.architecture_json and req.approved and compatible and complete else None
    )
    return {
        "req": req, "ip": ip, "arch": arch, "compatible": compatible, "complete": complete,
        "ready": bool(arch and arch.approved and arch.blocks and arch.recommended_topology),
    }


class PdkLimits(BaseModel):
    name: str = Field(min_length=1, pattern=r"\S")
    nominal_vdd_v: float = Field(gt=0, allow_inf_nan=False)
    io_vdd_v: float = Field(gt=0, allow_inf_nan=False)


@router.post("/designs/{design_id}/chat-pdk")
def check_design_pdk(design_id: str, limits: PdkLimits, db: Session = Depends(get_db)) -> dict:
    design = db.get(Design, design_id)
    if not design or not design.requirements_json:
        raise HTTPException(status_code=404, detail="No saved design brief.")
    req = RequirementsAnalysisResult.model_validate(design.requirements_json)
    if limits.io_vdd_v < limits.nominal_vdd_v:
        raise HTTPException(status_code=422, detail="Check the nominal and I/O voltages.")
    try:
        supply = float((req.supply_voltage or "").lower().removesuffix("v").strip())
    except ValueError:
        raise HTTPException(status_code=422, detail="Specify the supply voltage in volts.") from None
    if not 0 < supply <= limits.nominal_vdd_v:
        raise HTTPException(status_code=422, detail="Check the design supply against nominal VDD.")
    req.pdk_name = limits.name.strip()
    result = validate_pdk_compatibility(
        req.pdk_name, req.process_node, req.supply_voltage, req.raw_prompt,
        {**limits.model_dump(), "name": req.pdk_name, "source": "user_supplied"},
    )
    req.pdk_validation = result
    req.pdk_compatibility_questions = result.questions
    req.conflicting_requirements = result.confirmed_incompatibilities
    req.clarification_questions = [q for q in req.clarification_questions if q.field != "pdk_name"]
    req.approved = False
    req.approved_at = None
    design.requirements_json = req.model_dump(mode="json")
    design.architecture_json = None
    design.status = "requirements_analyzed"
    db.commit()
    return result.model_dump()
