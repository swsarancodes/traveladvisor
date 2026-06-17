"""Load movement data and build shared analysis context."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any

from agents.expiry_watch import run_expiry_watch
from agents.pick_path_optimizer import run_pick_path_optimizer
from agents.slot_guard import run_slot_guard
from agents.slot_planner import run_slot_planner
from agents.velocity_analyzer import run_velocity_analyzer
from core.data_loader import load_movement_records
from core.preprocess import build_analysis_context
from schemas.request import WarehouseReportRequest
from schemas.response import AgentResponse, WarehouseReportResponse, utc_now


def load_context_from_path(
    warehouse_id: str,
    period: str,
    path: Path,
) -> dict[str, Any]:
    records = load_movement_records(path)
    return build_analysis_context(warehouse_id, period, records)


def load_context_from_request(request: WarehouseReportRequest) -> tuple[dict[str, Any], int]:
    file_path = request.resolved_file_path()
    if file_path is None:
        raise ValueError("No data source provided. Enable use_sample_data or pass file_path.")
    context = load_context_from_path(request.warehouse_id, request.period, file_path)
    return context, context["stats"]["total_skus"]


async def run_all_agents(
    warehouse_id: str,
    period: str,
    context: dict[str, Any],
) -> dict[str, AgentResponse]:
    results = await asyncio.gather(
        run_velocity_analyzer(warehouse_id, period, context),
        run_slot_guard(warehouse_id, period, context),
        run_pick_path_optimizer(warehouse_id, period, context),
        run_expiry_watch(warehouse_id, period, context),
        run_slot_planner(warehouse_id, period, context),
    )
    keys = [
        "velocity_analyzer",
        "slot_guard",
        "pick_path_optimizer",
        "expiry_watch",
        "slot_planner",
    ]
    return dict(zip(keys, results, strict=True))


def _collect_top_actions(agents: dict[str, AgentResponse], limit: int = 8) -> list[str]:
    actions: list[str] = []
    for name in ("slot_planner", "slot_guard", "expiry_watch", "pick_path_optimizer", "velocity_analyzer"):
        response = agents.get(name)
        if response and response.status == "success":
            actions.extend(response.recommendations[:3])
        if len(actions) >= limit:
            break
    return actions[:limit]


async def build_report(request: WarehouseReportRequest) -> WarehouseReportResponse:
    context, total_records = load_context_from_request(request)
    agents = await run_all_agents(request.warehouse_id, request.period, context)
    stats = context.get("stats", {})
    return WarehouseReportResponse(
        warehouse_id=request.warehouse_id,
        period=request.period,
        timestamp=utc_now(),
        total_records=total_records,
        summary=stats,
        agents=agents,
        top_actions=_collect_top_actions(agents),
    )


async def build_report_from_upload(
    warehouse_id: str,
    period: str,
    upload_path: Path,
) -> WarehouseReportResponse:
    context = load_context_from_path(warehouse_id, period, upload_path)
    agents = await run_all_agents(warehouse_id, period, context)
    stats = context.get("stats", {})
    return WarehouseReportResponse(
        warehouse_id=warehouse_id,
        period=period,
        timestamp=utc_now(),
        total_records=stats.get("total_skus", 0),
        summary=stats,
        agents=agents,
        top_actions=_collect_top_actions(agents),
    )


def save_upload_temp(content: bytes, suffix: str) -> Path:
    temp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    temp.write(content)
    temp.close()
    return Path(temp.name)