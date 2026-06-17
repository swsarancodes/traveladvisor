"""Consistent response schema shared by every warehouse agent."""

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AgentResponse(BaseModel):
    agent: str
    status: Literal["success", "error"]
    timestamp: datetime = Field(default_factory=utc_now)
    warehouse_id: str
    data_summary: dict[str, Any] = Field(default_factory=dict)
    insights: str = ""
    recommendations: list[str] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    error: str | None = None


class WarehouseReportResponse(BaseModel):
    warehouse_id: str
    period: str
    timestamp: datetime = Field(default_factory=utc_now)
    total_records: int
    summary: dict[str, Any] = Field(default_factory=dict)
    agents: dict[str, AgentResponse] = Field(default_factory=dict)
    top_actions: list[str] = Field(default_factory=list)