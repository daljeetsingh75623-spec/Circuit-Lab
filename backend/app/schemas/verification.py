from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class VerificationCheck(BaseModel):
    """Individual verification or physical design check result."""

    id: str
    category: Literal["erc", "pvt_corners", "monte_carlo", "drc", "lvs", "simulation"]
    status: Literal["passed", "failed", "not_verified", "not_executed"]
    summary: str
    details: Optional[str] = None


class VerificationResult(BaseModel):
    """Structured output of the Verification & Physical Design Agent."""

    verification_id: str
    design_id: str
    schematic_id: str
    signoff_ready: bool = False
    status: Literal["passed", "blocked", "not_verified"]
    checks: list[VerificationCheck] = Field(default_factory=list)
    blocking_issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime


class VerificationRunRequest(BaseModel):
    """Request payload for running verification checks."""

    corners: list[str] = Field(default_factory=lambda: ["tt", "ss", "ff"])
    check_drc_lvs: bool = True


class VerificationResponse(BaseModel):
    """API response wrapper for verification endpoints."""

    design_id: str
    status: str
    verification: Optional[VerificationResult] = None
    latest_run_id: Optional[str] = None
