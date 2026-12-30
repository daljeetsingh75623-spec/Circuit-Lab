from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class DesignCreate(BaseModel):
    """Schema for creating a new circuit design under a project."""

    design_name: str = Field(..., min_length=1, max_length=255)
    circuit_type: str = Field(..., min_length=1, max_length=100)
    requirements_json: Optional[dict[str, Any]] = None
    architecture_json: Optional[dict[str, Any]] = None
    schematic_json: Optional[dict[str, Any]] = None
    status: str = Field(default="draft", min_length=1, max_length=50)


class DesignUpdate(BaseModel):
    """Schema for updating an existing circuit design."""

    design_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    circuit_type: Optional[str] = Field(default=None, min_length=1, max_length=100)
    requirements_json: Optional[dict[str, Any]] = None
    architecture_json: Optional[dict[str, Any]] = None
    schematic_json: Optional[dict[str, Any]] = None
    status: Optional[str] = Field(default=None, min_length=1, max_length=50)


class DesignResponse(BaseModel):
    """Schema for circuit design API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: Optional[str] = None
    design_name: str
    circuit_type: str
    requirements_json: Optional[dict[str, Any]]
    architecture_json: Optional[dict[str, Any]]
    schematic_json: Optional[dict[str, Any]]
    status: str
    created_at: datetime
    updated_at: datetime
