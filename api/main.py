"""FastAPI app — warehouse slotting optimization with LLM-only agents."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any

from dotenv import load_dotenv
from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from agents.expiry_watch import run_expiry_watch
from agents.pick_path_optimizer import run_pick_path_optimizer
from agents.slot_guard import run_slot_guard
from agents.slot_planner import run_slot_planner
from agents.velocity_analyzer import run_velocity_analyzer
from core.pipeline import (
    build_report,
    build_report_from_upload,
    load_context_from_path,
    load_context_from_request,
    save_upload_temp,
)
from schemas.request import MOCK_WAREHOUSE_REPORT_REQUEST, WarehouseReportRequest
from schemas.response import AgentResponse, WarehouseReportResponse

APP_VERSION = "0.2.0"

ReportRequestBody = Annotated[
    WarehouseReportRequest,
    Body(
        openapi_examples={
            "sample_csv": {
                "summary": "Bundled sample CSV (ready to run)",
                "description": (
                    "Uses data/sample_movement.csv on the server. "
                    "Click Execute — no file upload needed."
                ),
                "value": MOCK_WAREHOUSE_REPORT_REQUEST,
            },
        },
    ),
]

AgentRunner = Callable[[str, str, dict[str, Any]], Awaitable[AgentResponse]]

WarehouseIdForm = Annotated[
    str,
    Form(description="Warehouse identifier.", examples=["DM-WH-042"]),
]
PeriodForm = Annotated[
    str,
    Form(description="Analysis window label.", examples=["last_30_days"]),
]
MovementUpload = Annotated[
    UploadFile,
    File(..., description="CSV or Excel movement file with SKU, Location, Picks, Zone, etc."),
]

AGENT_ENDPOINTS: list[tuple[str, AgentRunner, str]] = [
    ("velocity", run_velocity_analyzer, "VelocityAnalyzer"),
    ("slot-guard", run_slot_guard, "SlotGuard"),
    ("pick-path", run_pick_path_optimizer, "PickPathOptimizer"),
    ("expiry", run_expiry_watch, "ExpiryWatch"),
    ("slot-planner", run_slot_planner, "SlotPlanner"),
]

app = FastAPI(
    title="Warehouse Slotting Optimizer",
    description="Multi-agent warehouse slotting report — CSV/Excel input.",
    version=APP_VERSION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


@app.post(
    "/report",
    response_model=WarehouseReportResponse,
    summary="Full slotting report (all 5 agents)",
    description="Analyze bundled synthetic data or a server-side CSV/Excel path.",
)
async def report(request: ReportRequestBody) -> WarehouseReportResponse:
    try:
        return await build_report(request)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _validate_upload_suffix(filename: str | None) -> str:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in {".csv", ".xlsx", ".xls"}:
        raise HTTPException(status_code=400, detail="Upload a .csv, .xlsx, or .xls file")
    return suffix


async def _run_agent_upload(
    agent_runner: AgentRunner,
    warehouse_id: str,
    period: str,
    file: UploadFile,
) -> AgentResponse:
    suffix = _validate_upload_suffix(file.filename)
    content = await file.read()
    temp_path = save_upload_temp(content, suffix)
    try:
        context = load_context_from_path(warehouse_id, period, temp_path)
        return await agent_runner(warehouse_id, period, context)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        temp_path.unlink(missing_ok=True)


@app.post(
    "/report/upload",
    response_model=WarehouseReportResponse,
    summary="Upload CSV/Excel and generate report",
    description="Upload your movement file — all 5 agents analyze your data.",
)
async def report_upload(
    file: MovementUpload,
    warehouse_id: WarehouseIdForm = "DM-WH-042",
    period: PeriodForm = "last_30_days",
) -> WarehouseReportResponse:
    suffix = _validate_upload_suffix(file.filename)
    content = await file.read()
    temp_path = save_upload_temp(content, suffix)
    try:
        return await build_report_from_upload(warehouse_id, period, temp_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        temp_path.unlink(missing_ok=True)


async def _run_single_agent(agent_runner: AgentRunner, request: WarehouseReportRequest) -> AgentResponse:
    try:
        context, _ = load_context_from_request(request)
        return await agent_runner(request.warehouse_id, request.period, context)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _register_agent_routes(slug: str, agent_runner: AgentRunner, summary: str) -> None:
    @app.post(
        f"/agents/{slug}",
        response_model=AgentResponse,
        summary=summary,
        description="Analyze bundled sample data or a server-side file path (JSON body).",
    )
    async def agent_json(request: ReportRequestBody) -> AgentResponse:
        return await _run_single_agent(agent_runner, request)

    @app.post(
        f"/agents/{slug}/upload",
        response_model=AgentResponse,
        summary=f"{summary} (upload)",
        description="Upload your CSV/Excel — this agent analyzes your file directly.",
    )
    async def agent_upload(
        file: MovementUpload,
        warehouse_id: WarehouseIdForm = "DM-WH-042",
        period: PeriodForm = "last_30_days",
    ) -> AgentResponse:
        return await _run_agent_upload(agent_runner, warehouse_id, period, file)


for _slug, _runner, _summary in AGENT_ENDPOINTS:
    _register_agent_routes(_slug, _runner, _summary)