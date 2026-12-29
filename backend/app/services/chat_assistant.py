import re
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.design import Design
from app.schemas.chat import ChatIntent, ChatResponse
from app.schemas.requirements import RequirementsAnalysisResult
from app.services.knowledge_base import search_knowledge_base
from app.services.requirements_analyzer import _extract_supply_voltage, analyze_requirements

_GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|good\s+(morning|afternoon|evening)|greetings)[\s!.,?]*$",
    re.IGNORECASE,
)
_PARAM_UPDATE_RE = re.compile(
    r"\b(change|update|set|modify)\b.*\b(supply|vdd|gain|gbwp|bandwidth|pdk|process)\b",
    re.IGNORECASE,
)
_IP_REUSE_RE = re.compile(
    r"\b(reuse|existing\s+(?:ip|amplifier|ctle|design)|similar\s+ip|knowledge\s+base)\b",
    re.IGNORECASE,
)
_DEBUG_RE = re.compile(
    r"\b(debug|error|floating|erc|drc|lvs|convergence|why\s+did\s+it\s+fail)\b",
    re.IGNORECASE,
)
_EXPLAIN_RE = re.compile(
    r"^\s*(explain|what\s+is|how\s+does|why\s+use)\b",
    re.IGNORECASE,
)
_GENERAL_RE = re.compile(
    r"^\s*(help|what\s+can\s+you\s+do|how\s+do\s+i\s+start)\b",
    re.IGNORECASE,
)


def classify_intent(message: str) -> ChatIntent:
    """Classify a user chat message into a conversational intent."""
    if _GREETING_RE.match(message):
        return "greeting"
    if _GENERAL_RE.match(message):
        return "general_question"
    if _PARAM_UPDATE_RE.search(message):
        return "parameter_update"
    if _IP_REUSE_RE.search(message):
        return "ip_reuse_query"
    if _DEBUG_RE.search(message):
        return "debug_verification"
    if _EXPLAIN_RE.match(message):
        return "explain_circuit"
    return "new_design"


def handle_chat_message(
    message: str,
    db: Session,
    design_id: Optional[str] = None,
    use_llm: bool = True,
) -> ChatResponse:
    """Route a conversational message based on classified intent."""
    intent = classify_intent(message)
    design = db.get(Design, design_id) if design_id else None

    if intent == "greeting":
        return ChatResponse(
            intent=intent,
            reply="Hello! I'm Circuit Lab. What analog circuit would you like to design or work on today?",
            design_id=design_id,
            next_steps=["Describe a circuit (e.g., Differential CTLE or Two-stage Op-Amp)", "Ask to search existing IP"],
        )

    if intent == "general_question":
        return ChatResponse(
            intent=intent,
            reply=(
                "I can help you extract analog IC requirements, search existing IP in our knowledge base, "
                "propose a circuit architecture, generate a transistor-level schematic and SPICE netlist, "
                "size devices, and prepare simulation & verification."
            ),
            design_id=design_id,
        )

    previous = (design.requirements_json or {}).get("raw_prompt") if design else None
    updated: dict[str, Any] = {}
    if intent == "parameter_update":
        m_vdd = re.search(r"(\d+(?:\.\d+)?)\s*v\b", message, re.IGNORECASE)
        if m_vdd and ("supply" in message.lower() or "vdd" in message.lower()):
            updated["supply_voltage"] = f"{m_vdd.group(1)} V"

        if previous:
            message = re.sub(r"\bto\s+(?=\d)", "", message, flags=re.IGNORECASE)
        elif design and design.requirements_json and updated:
            reqs = {**design.requirements_json, **updated, "approved": False}
            design.requirements_json = reqs
            design.requirements_json["pdk_validation"] = None
            design.architecture_json = None
            db.commit()
            return ChatResponse(
                intent=intent,
                reply=f"Updated {', '.join(f'{k} to {v}' for k, v in updated.items())}. Please review and approve.",
                design_id=design.id,
                extracted_requirements=reqs,
                updated_fields=updated,
            )

        if not previous:
            return ChatResponse(
                intent=intent,
                reply="I detected a parameter update request. Specify the parameter and value (e.g., 'Change supply voltage to 1.8V') with an active design.",
                design_id=design_id,
                updated_fields=updated,
            )

    if intent == "ip_reuse_query":
        reqs = (
            RequirementsAnalysisResult.model_validate(design.requirements_json)
            if design and design.requirements_json
            else None
        )
        ip_dec = search_knowledge_base(db, reqs=reqs, query_text=message, exclude_design_id=design_id)
        return ChatResponse(
            intent=intent,
            reply=f"Knowledge base search complete ({ip_dec.decision}): {ip_dec.rationale}",
            design_id=design_id,
            ip_decision=ip_dec,
        )

    if intent == "debug_verification":
        if design and design.schematic_json:
            val = design.schematic_json.get("validation") or {}
            errs = val.get("errors") or []
            if errs:
                return ChatResponse(
                    intent=intent,
                    reply=f"Found {len(errs)} ERC error(s): {'; '.join(errs)}. Fix the pin/net connections and re-validate.",
                    design_id=design.id,
                )
        return ChatResponse(
            intent=intent,
            reply="No active ERC errors found, or no schematic has been generated yet.",
            design_id=design_id,
        )

    if intent == "explain_circuit":
        return ChatResponse(
            intent=intent,
            reply="A differential CTLE boosts high-frequency gain using RC source degeneration (often with switchable peaking capacitors) and uses CMFB to stabilize the output common-mode voltage.",
            design_id=design_id,
        )

    # Extractors take the first match, so prefer the most recent answer.
    prompt = f"{message}\n{previous}" if previous else message
    if previous:
        old_supply = _extract_supply_voltage(previous)[1]
        if old_supply and _extract_supply_voltage(message)[0]:
            prompt = message + "\n" + previous.replace(old_supply, "")
    reqs = analyze_requirements(prompt=prompt, use_llm=use_llm)
    ip_dec = search_knowledge_base(db, reqs=reqs, query_text=prompt, exclude_design_id=design_id)
    if design:
        design.architecture_json = None
        design.requirements_json = reqs.model_dump(mode="json")
        design.status = "requirements_analyzed"
        if reqs.circuit_type:
            design.circuit_type = reqs.circuit_type
        db.commit()

    return ChatResponse(
        intent=intent,
        reply=(
            "I've updated the design brief." if previous
            else "I've started a design brief. You can adjust the targets here."
        ),
        design_id=design_id,
        extracted_requirements=reqs.model_dump(mode="json"),
        ip_decision=ip_dec,
        updated_fields=updated,
        next_steps=["Review extracted requirements", "Approve Reuse/Modify/New Design decision"],
    )
