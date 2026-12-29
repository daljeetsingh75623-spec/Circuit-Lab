from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    """Schema for creating a new project."""

    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    target_process_node: Optional[str] = Field(default=None, max_length=100)
    pdk_name: Optional[str] = Field(default=None, max_length=100)
    status: str = Field(default="draft", min_length=1, max_length=50)


class ProjectUpdate(BaseModel):
    """Schema for updating an existing project."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    target_process_node: Optional[str] = Field(default=None, max_length=100)
    pdk_name: Optional[str] = Field(default=None, max_length=100)
    status: Optional[str] = Field(default=None, min_length=1, max_length=50)


class ProjectResponse(BaseModel):
    """Schema for project API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str]
    target_process_node: Optional[str]
    pdk_name: Optional[str]
    status: str
    created_at: datetime
    updated_at: datetime
