"""Pydantic models for the /agent API."""

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class AgentRequest(BaseModel):
    request: str = Field(..., description="Natural language request describing the document to produce.")

    @field_validator("request")
    @classmethod
    def validate_request(cls, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("request must be a string")
        stripped = value.strip()
        if not stripped:
            raise ValueError("request must not be empty")
        if len(stripped) < 10:
            raise ValueError("request is too short to plan against (minimum 10 characters)")
        return stripped


class PlannedTask(BaseModel):
    id: int
    task: str
    tool: Optional[str] = None


class ExecutedTask(BaseModel):
    id: int
    task: str
    tool_used: Optional[str] = None
    output_preview: str
    status: str


class AgentResponse(BaseModel):
    status: str
    request_id: str
    document_type: str
    used_llm_fallback: bool
    execution_plan: list[PlannedTask]
    completed_tasks: list[ExecutedTask]
    document_path: str
    elapsed_seconds: float
