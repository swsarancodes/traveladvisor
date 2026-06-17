"""SlotPlanner – consolidated re-slotting plan (LLM-only)."""

from __future__ import annotations

from typing import Any

from agents.base import run_llm_agent
from core.utils import SLOT_PLANNER_PROMPT
from schemas.response import AgentResponse

AGENT_NAME = "slot_planner"


async def run_slot_planner(
    warehouse_id: str,
    period: str,
    context: dict[str, Any],
) -> AgentResponse:
    return await run_llm_agent(
        AGENT_NAME,
        "SlotPlanner",
        SLOT_PLANNER_PROMPT,
        warehouse_id,
        period,
        context,
    )