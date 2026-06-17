"""Shared LLM-only agent runner for warehouse slotting."""

from __future__ import annotations

from typing import Any

from core.config import get_settings
from core.crof_client import get_crof_client
from core.utils import build_error_response, format_context_for_llm
from schemas.response import AgentResponse, utc_now


def _fallback_synthesis(agent_label: str, context: dict[str, Any]) -> dict[str, str | list[str]]:
    stats = context.get("stats") or {}
    insights = (
        f"{agent_label} analyzed {stats.get('total_skus', 0)} SKUs for warehouse "
        f"{context.get('warehouse_id')}. "
        f"Detected {stats.get('misplaced_count', 0)} misplaced items and "
        f"{stats.get('expiry_risk_count', 0)} expiry risks."
    )
    recommendations = [
        f"Review {stats.get('misplaced_count', 0)} misplaced SKUs for re-slotting",
        f"Address {stats.get('expiry_risk_count', 0)} near-expiry items first",
        f"Golden zone utilization is {stats.get('golden_zone_utilization_pct', 0)}%",
    ]
    tips = [
        "Run this report daily before the morning pick wave",
        "Prioritize golden zone for A-class SKUs",
        "Batch re-slot moves by aisle to reduce downtime",
    ]
    return {"insights": insights, "recommendations": recommendations, "tips": tips}


async def run_llm_agent(
    agent_name: str,
    agent_label: str,
    system_prompt: str,
    warehouse_id: str,
    period: str,
    context: dict[str, Any],
) -> AgentResponse:
    settings = get_settings()
    crof = get_crof_client()

    if not crof.available:
        return build_error_response(
            agent_name,
            warehouse_id,
            "CROFAI_API_KEY is not configured",
        )

    user_prompt = (
        f"Warehouse: {warehouse_id}\n"
        f"Analysis period: {period}\n\n"
        f"Movement analysis context:\n{format_context_for_llm(context)}"
    )

    try:
        synthesis = crof.synthesize(system_prompt, user_prompt)
    except Exception as exc:
        return build_error_response(agent_name, warehouse_id, str(exc))

    if not synthesis.get("insights"):
        synthesis = _fallback_synthesis(agent_label, context)

    return AgentResponse(
        agent=agent_name,
        status="success",
        timestamp=utc_now(),
        warehouse_id=warehouse_id,
        data_summary={
            "stats": context.get("stats", {}),
            "samples_used": {
                "velocity_top": len(context.get("velocity_top", [])),
                "misplaced": len(context.get("misplaced_samples", [])),
                "expiry_risks": len(context.get("expiry_risks", [])),
            },
        },
        insights=str(synthesis.get("insights", "")),
        recommendations=[str(item) for item in synthesis.get("recommendations", [])],
        tips=[str(item) for item in synthesis.get("tips", [])],
        sources=[f"CrofAI {settings.crofai_model} (LLM-only analysis)"],
    )