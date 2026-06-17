# Warehouse Slotting Optimizer

> *Five independent AI scouts. One daily slotting report. Built on Groq speed.*

Warehouse Slotting Optimizer is a **multi-agent LLM platform** for warehouse managers. Submit inventory movement data (CSV/Excel or bundled synthetic sample) and five specialist agents analyze velocity, misplaced stock, pick paths, expiry risk, and re-slot recommendations.

Used in the style of daily slotting reviews at large retail warehouses (D-Mart, Amazon FC operations).

## Architecture

```
Warehouse Manager → API / file upload
         ↓ (parallel calls)
    ┌────┴────┬──────────┬────────────┬─────────────┐
    │         │          │            │             │
Velocity  SlotGuard  PickPath   ExpiryWatch  SlotPlanner
Analyzer
         ↓
    Groq LLM (shared model) → unified slotting report
```

**Key principles:**
- Agents are 100% independent — no shared state, no inter-agent communication
- **LLM-only** — no external weather/news/geo APIs; only `GROQ_API_KEY` required
- CSV/Excel parsed in Python, summarized, then passed to each agent
- Synthetic demo data generated via script (no real WMS connection needed)

## The 5 Agents

| Agent | Role |
|-------|------|
| **VelocityAnalyzer** | Fast vs slow movers, ABC class, dead stock |
| **SlotGuard** | Misplaced stock — wrong zone or slot tier |
| **PickPathOptimizer** | Pick path efficiency, travel distance, golden zone use |
| **ExpiryWatch** | Expiry risk, FEFO violations, near-expiry alerts |
| **SlotPlanner** | Prioritized daily re-slot move list |

## Project Structure

```
travel-advisor/
├── agents/                 # 5 LLM-only warehouse agents
├── api/                    # FastAPI routes
├── core/                   # Groq client, parser, preprocessing, pipeline
├── schemas/                # Pydantic models
├── scripts/                # Synthetic data generator
├── data/                   # Generated sample_movement.csv / .xlsx
├── .env                    # GROQ_API_KEY (copy from .env.example)
├── pyproject.toml          # uv package manager
└── run.ps1 / run.sh        # Startup scripts
```

## Quick Start

### 1. Install dependencies (uv)

```bash
cd travel-advisor
uv sync
```

### 2. Generate synthetic movement data

```bash
uv run python scripts/generate_synthetic_data.py
```

Creates `data/sample_movement.csv` and `data/sample_movement.xlsx` with intentional slotting issues for the agents to find.

### 3. Configure environment

```bash
cp .env.example .env
# Set GROQ_API_KEY
```

### 4. Run

**Windows (PowerShell):**
```powershell
.\run.ps1
```

**Linux / macOS:**
```bash
chmod +x run.sh
./run.sh
```

Open **http://localhost:8000/docs**

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/report` | Full report using sample data or `file_path` |
| `POST` | `/report/upload` | Upload CSV/Excel + generate report |
| `POST` | `/agents/velocity` | VelocityAnalyzer only |
| `POST` | `/agents/slot-guard` | SlotGuard only |
| `POST` | `/agents/pick-path` | PickPathOptimizer only |
| `POST` | `/agents/expiry` | ExpiryWatch only |
| `POST` | `/agents/slot-planner` | SlotPlanner only |

### Example: report with bundled synthetic data

```json
POST /report
{
  "warehouse_id": "DM-WH-042",
  "period": "last_30_days",
  "use_sample_data": true
}
```

### Example: upload your own file

```
POST /report/upload
Form: warehouse_id=DM-WH-042, period=last_30_days, file=<movement.csv>
```

## Supported CSV/Excel Columns

Flexible header aliases are supported:

| Field | Accepted column names |
|-------|---------------------|
| SKU | `SKU`, `Item Code`, `Product ID` |
| Product | `Product Name`, `Description` |
| Slot | `Location`, `Bin`, `Slot`, `Rack` |
| Zone | `Zone`, `Area` |
| Picks | `Picks`, `Pick Count`, `Outbound Qty` |
| Putaways | `Putaways`, `Inbound Qty` |
| Last pick | `Last Pick Date`, `Last Movement` |
| Expiry | `Expiry Date`, `Best Before` (optional) |
| Stock | `On Hand`, `QOH`, `Stock` |
| Distance | `Pick Distance (m)`, `Avg Pick Distance` |

## License

MIT