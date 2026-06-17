"""ExpiryWatch – expiry risk and FEFO analysis (LLM-only)."""

from __future__ import annotations

from typing import Any

from agents.base import run_llm_agent
from core.utils import EXPIRY_WATCH_PROMPT
from schemas.response import AgentResponse

AGENT_NAME = "expiry_watch"


async def run_expiry_watch(
    warehouse_id: str,
    period: str,
    context: dict[str, Any],
) -> AgentResponse:
    return await run_llm_agent(
        AGENT_NAME,
        "ExpiryWatch",
        EXPIRY_WATCH_PROMPT,
        warehouse_id,
        period,
        context,
    )