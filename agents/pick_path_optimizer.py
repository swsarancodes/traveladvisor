"""PickPathOptimizer – pick path efficiency analysis (LLM-only)."""

from __future__ import annotations

from typing import Any

from agents.base import run_llm_agent
from core.utils import PICK_PATH_PROMPT
from schemas.response import AgentResponse

AGENT_NAME = "pick_path_optimizer"


async def run_pick_path_optimizer(
    warehouse_id: str,
    period: str,
    context: dict[str, Any],
) -> AgentResponse:
    return await run_llm_agent(
        AGENT_NAME,
        "PickPathOptimizer",
        PICK_PATH_PROMPT,
        warehouse_id,
        period,
        context,
    )