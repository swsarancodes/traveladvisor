# Warehouse Slotting Optimizer

> *Five independent AI scouts. One daily slotting report. Powered by CrofAI.*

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
    CrofAI LLM (kimi-k2.5-lightning) → unified slotting report
```

**Key principles:**
- Agents are 100% independent — no shared state, no inter-agent communication
- **LLM-only** — only `CROFAI_API_KEY` required (OpenAI-compatible API)
- Default model: **kimi-k2.5-lightning** via `https://crof.ai/v1`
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
├── core/                   # CrofAI client, parser, preprocessing, pipeline
├── schemas/                # Pydantic models
├── scripts/                # Synthetic data generator
├── data/                   # Generated sample_movement.csv / .xlsx
├── opencode.json           # OpenCode CrofAI provider config
├── .env                    # CROFAI_API_KEY (copy from .env.example)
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
# Set CROFAI_API_KEY from https://crof.ai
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

## Swagger UI

Swagger at `/docs` lists **POST endpoints only** — focused on report and agent calls.

### Try it out with bundled sample data (no upload)

JSON endpoints pre-fill a working request body:

```json
{
  "warehouse_id": "DM-WH-042",
  "period": "last_30_days",
  "use_sample_data": true
}
```

Open any JSON endpoint (e.g. `POST /report` or `POST /agents/velocity`), click **Try it out**, then **Execute**. This uses `data/sample_movement.csv` on the server.

### Try it out with your own CSV/Excel

Use any endpoint ending in `/upload`:

1. Click **Try it out**
2. Choose your `.csv`, `.xlsx`, or `.xls` file
3. Leave `warehouse_id` and `period` as defaults (or change them)
4. Click **Execute**

## CrofAI Integration

Uses the [OpenAI Python SDK](https://github.com/openai/openai-python) with CrofAI's compatible endpoint:

```python
from openai import OpenAI

client = OpenAI(
    base_url="https://crof.ai/v1",
    api_key="your-api-key",
)
response = client.chat.completions.create(
    model="kimi-k2.5-lightning",
    messages=[{"role": "user", "content": "Hello!"}],
)
```

### Check usage

```bash
curl https://crof.ai/usage_api/ \
  -H "Authorization: Bearer YOUR_API_KEY"
```

### List models

```bash
curl https://crof.ai/v1/models \
  -H "Authorization: Bearer YOUR_API_KEY"
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/report` | Full report — bundled sample data or server `file_path` (JSON) |
| `POST` | `/report/upload` | Upload CSV/Excel — all 5 agents analyze your file |
| `POST` | `/agents/velocity` | VelocityAnalyzer — bundled sample or `file_path` (JSON) |
| `POST` | `/agents/velocity/upload` | VelocityAnalyzer — your uploaded file |
| `POST` | `/agents/slot-guard` | SlotGuard — bundled sample or `file_path` (JSON) |
| `POST` | `/agents/slot-guard/upload` | SlotGuard — your uploaded file |
| `POST` | `/agents/pick-path` | PickPathOptimizer — bundled sample or `file_path` (JSON) |
| `POST` | `/agents/pick-path/upload` | PickPathOptimizer — your uploaded file |
| `POST` | `/agents/expiry` | ExpiryWatch — bundled sample or `file_path` (JSON) |
| `POST` | `/agents/expiry/upload` | ExpiryWatch — your uploaded file |
| `POST` | `/agents/slot-planner` | SlotPlanner — bundled sample or `file_path` (JSON) |
| `POST` | `/agents/slot-planner/upload` | SlotPlanner — your uploaded file |

### Example: report with bundled synthetic data

```json
POST /report
{
  "warehouse_id": "DM-WH-042",
  "period": "last_30_days",
  "use_sample_data": true
}
```

### Example: single agent with your CSV

```bash
curl -X POST http://localhost:8000/agents/velocity/upload \
  -F "file=@data/sample_movement.csv" \
  -F "warehouse_id=DM-WH-042" \
  -F "period=last_30_days"
```

## OpenCode Integration

An `opencode.json` is included for [OpenCode](https://opencode.ai) with CrofAI as provider. Set your key:

```bash
export CROFAI_API_KEY="your-api-key-here"
```

Then run `opencode` and select **kimi-k2.5-lightning**.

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