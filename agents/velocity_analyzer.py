"""VelocityAnalyzer – fast/slow moving SKU classification (LLM-only)."""

from __future__ import annotations

from typing import Any

from agents.base import run_llm_agent
from core.utils import VELOCITY_ANALYZER_PROMPT
from schemas.response import AgentResponse

AGENT_NAME = "velocity_analyzer"


async def run_velocity_analyzer(
    warehouse_id: str,
    period: str,
    context: dict[str, Any],
) -> AgentResponse:
    return await run_llm_agent(
        AGENT_NAME,
        "VelocityAnalyzer",
        VELOCITY_ANALYZER_PROMPT,
        warehouse_id,
        period,
        context,
    )