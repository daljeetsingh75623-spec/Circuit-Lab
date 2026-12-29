from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

ChatIntent = Literal[
    "greeting",
    "general_question",
    "new_design",
    "parameter_update",
    "ip_reuse_query",
    "explain_circuit",
    "debug_verification",
]


class KnowledgeBaseMatch(BaseModel):
    """A candidate reusable IP/IC design retrieved from the database."""

    design_id: str
    design_name: str
    circuit_type: str
    pdk_name: Optional[str] = None
    supply_voltage: Optional[str] = None
    similarity_score: float
    reusable_blocks: list[str] = Field(default_factory=list)
    required_modifications: list[str] = Field(default_factory=list)
    compatibility_gaps: list[str] = Field(default_factory=list)
    verification_evidence: str = "unverified"


class IPReuseDecision(BaseModel):
    """Structured Reuse / Modify / New Design recommendation."""

    decision: Literal["REUSE", "MODIFY", "NEW_DESIGN"]
    rationale: str
    recommended_source_design_id: Optional[str] = None
    matches: list[KnowledgeBaseMatch] = Field(default_factory=list)


class ChatRequest(BaseModel):
    """Request payload for the conversational Design Chat endpoint."""

    message: str = Field(..., min_length=1)
    design_id: Optional[str] = None
    use_llm: bool = True


class ChatResponse(BaseModel):
    """Structured response from the conversational assistant."""

    intent: ChatIntent
    reply: str
    design_id: Optional[str] = None
    extracted_requirements: Optional[dict[str, Any]] = None
    ip_decision: Optional[IPReuseDecision] = None
    updated_fields: dict[str, Any] = Field(default_factory=dict)
    next_steps: list[str] = Field(default_factory=list)
