# Travel Advisor – Groq-Powered Multi-Agent Travel Intelligence

> *Five independent AI scouts. One epic journey. Built on Groq speed.*

Travel Advisor is a modular **Travel Intelligence Platform** where 5 independent agents help users plan, explore, and experience any destination. Each agent specializes in one aspect of travel planning using a dedicated free data API + **Groq LLM** for synthesis.

## Architecture

```
User → Streamlit / API client
         ↓ (parallel calls)
    ┌────┴────┬────────┬──────────┬─────────────┐
    │         │        │          │             │
WeatherGuard TerraFacts Spotlight  Pulse   TrendVoyage
    │         │        │          │             │
OpenWeather REST     Geoapify   NewsAPI    TinyFish
            Countries                      Search
         ↓
    Groq LLM (shared model) → unified trip report
```

**Key principles:**
- Agents are 100% independent — no shared state, no inter-agent communication
- All agents use the same Groq model (`openai/gpt-oss-120b` by default)
- Frontend calls all 5 endpoints in parallel

## The 5 Agents

| Agent | Role | API |
|-------|------|-----|
| **WeatherGuard** | Forecast, safety, packing tips | [OpenWeather 2.5 (free)](https://openweathermap.org/api) |
| **TerraFacts** | Culture, demographics, visas | [REST Countries](https://restcountries.com) |
| **Spotlight** | Attractions & POIs | [Geoapify](https://api.geoapify.com) |
| **Pulse** | Local news & events | [NewsAPI](https://newsapi.org) |
| **TrendVoyage** | Trending travel ideas & community tips | [TinyFish Search API](https://search.tinyfish.ai) |

## Project Structure

```
travel-advisor/
├── agents/                 # 5 standalone agents
├── core/                   # Groq client + shared utils
├── api/                    # FastAPI routes
├── frontend/               # Streamlit dashboard
├── schemas/                # Pydantic response models
├── .env                    # API keys (copy from .env.example)
├── pyproject.toml          # uv package manager
└── run.sh / run.ps1        # Startup scripts
```

## Quick Start

### 1. Install dependencies (uv)

```bash
cd travel-advisor
uv sync
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in: GROQ_API_KEY, OPENWEATHER_API_KEY, TINYFISH_API_KEY, GEOAPIFY_KEY, NEWSAPI_KEY
```

### 3. Run

**Windows (PowerShell):**
```powershell
.\run.ps1
```

**Linux / macOS:**
```bash
chmod +x run.sh
./run.sh
```

**Or run separately:**
```bash
uv run uvicorn api.main:app --reload --port 8000
uv run streamlit run frontend/streamlit_app.py
```

## API Endpoints (planned)

| Method | Endpoint | Agent |
|--------|----------|-------|
| `POST` | `/agents/weather-guard` | WeatherGuard |
| `POST` | `/agents/terrafacts` | TerraFacts |
| `POST` | `/agents/spotlight` | Spotlight |
| `POST` | `/agents/pulse` | Pulse |
| `POST` | `/agents/trendvoyage` | TrendVoyage |
| `POST` | `/agents/all` | All 5 in parallel |

## Response Schema

Every agent returns a consistent JSON shape:

```json
{
  "agent": "weather_guard",
  "status": "success",
  "timestamp": "2026-06-16T12:00:00Z",
  "destination": "Mumbai",
  "data_summary": {},
  "insights": "...",
  "recommendations": ["..."],
  "tips": ["..."],
  "sources": ["Open-Meteo", "Groq Llama-3.3-70B"]
}
```

## License

MIT