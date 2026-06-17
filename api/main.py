"""FastAPI app — warehouse slotting optimization with LLM-only agents."""

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from agents.expiry_watch import run_expiry_watch
from agents.pick_path_optimizer import run_pick_path_optimizer
from agents.slot_guard import run_slot_guard
from agents.slot_planner import run_slot_planner
from agents.velocity_analyzer import run_velocity_analyzer
from core.config import CROF_BASE_URL, SAMPLE_CSV, SAMPLE_XLSX, get_settings
from core.crof_client import get_crof_client
from core.pipeline import (
    build_report,
    build_report_from_upload,
    load_context_from_request,
    save_upload_temp,
)
from schemas.request import WarehouseReportRequest
from schemas.response import AgentResponse, WarehouseReportResponse

APP_VERSION = "0.2.0"

app = FastAPI(
    title="Warehouse Slotting Optimizer",
    description="CrofAI-powered multi-agent warehouse slotting report — LLM-only, CSV/Excel input.",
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


@app.get("/health", tags=["system"])
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "warehouse-slotting",
        "version": APP_VERSION,
        "crofai_configured": bool(settings.crofai_api_key),
        "crofai_model": settings.crofai_model,
        "crofai_base_url": CROF_BASE_URL,
        "sample_csv_exists": SAMPLE_CSV.exists(),
        "sample_xlsx_exists": SAMPLE_XLSX.exists(),
        "agents": [
            "velocity_analyzer",
            "slot_guard",
            "pick_path_optimizer",
            "expiry_watch",
            "slot_planner",
        ],
    }


@app.get("/models", tags=["crofai"])
async def list_models() -> dict:
    """Proxy CrofAI /v1/models — list available models."""
    crof = get_crof_client()
    if not crof.available:
        raise HTTPException(status_code=503, detail="CROFAI_API_KEY is not configured")
    try:
        return crof.list_models()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/usage", tags=["crofai"])
async def usage() -> dict:
    """Proxy CrofAI /usage_api/ — remaining credits and daily requests."""
    crof = get_crof_client()
    if not crof.available:
        raise HTTPException(status_code=503, detail="CROFAI_API_KEY is not configured")
    try:
        return crof.get_usage()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post(
    "/report",
    response_model=WarehouseReportResponse,
    summary="Full slotting report (all 5 agents)",
    description="Analyze bundled synthetic data or a server-side CSV/Excel path.",
)
async def report(request: WarehouseReportRequest) -> WarehouseReportResponse:
    try:
        return await build_report(request)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post(
    "/report/upload",
    response_model=WarehouseReportResponse,
    summary="Upload CSV/Excel and generate report",
)
async def report_upload(
    warehouse_id: str = Form(..., examples=["DM-WH-042"]),
    period: str = Form(default="last_30_days"),
    file: UploadFile = File(...),
) -> WarehouseReportResponse:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".csv", ".xlsx", ".xls"}:
        raise HTTPException(status_code=400, detail="Upload a .csv, .xlsx, or .xls file")

    content = await file.read()
    temp_path = save_upload_temp(content, suffix)
    try:
        return await build_report_from_upload(warehouse_id, period, temp_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        temp_path.unlink(missing_ok=True)


async def _run_single_agent(agent_runner, request: WarehouseReportRequest) -> AgentResponse:
    try:
        context, _ = load_context_from_request(request)
        return await agent_runner(request.warehouse_id, request.period, context)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/agents/velocity", response_model=AgentResponse, summary="VelocityAnalyzer")
async def velocity(request: WarehouseReportRequest) -> AgentResponse:
    return await _run_single_agent(run_velocity_analyzer, request)


@app.post("/agents/slot-guard", response_model=AgentResponse, summary="SlotGuard")
async def slot_guard_route(request: WarehouseReportRequest) -> AgentResponse:
    return await _run_single_agent(run_slot_guard, request)


@app.post("/agents/pick-path", response_model=AgentResponse, summary="PickPathOptimizer")
async def pick_path(request: WarehouseReportRequest) -> AgentResponse:
    return await _run_single_agent(run_pick_path_optimizer, request)


@app.post("/agents/expiry", response_model=AgentResponse, summary="ExpiryWatch")
async def expiry(request: WarehouseReportRequest) -> AgentResponse:
    return await _run_single_agent(run_expiry_watch, request)


@app.post("/agents/slot-planner", response_model=AgentResponse, summary="SlotPlanner")
async def slot_planner_route(request: WarehouseReportRequest) -> AgentResponse:
    return await _run_single_agent(run_slot_planner, request)