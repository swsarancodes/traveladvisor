"""FastAPI app — one route per external data API."""

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from agents.pulse import run_pulse
from agents.spotlight import run_spotlight
from agents.terrafacts import run_terrafacts
from agents.trendvoyage import run_trendvoyage
from agents.weather_guard import run_weather_guard
from core.config import get_settings
from schemas.request import TripRequest
from schemas.response import AgentResponse

APP_VERSION = "0.1.7"

app = FastAPI(
    title="Travel Advisor",
    description="Groq-powered travel intelligence — one endpoint per data provider.",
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
        "service": "travel-advisor",
        "version": APP_VERSION,
        "endpoints": [
            {"path": "/openweather", "agent": "WeatherGuard", "api": "OpenWeather 2.5"},
            {"path": "/restcountries", "agent": "TerraFacts", "api": "REST Countries v5"},
            {"path": "/geoapify", "agent": "Spotlight", "api": "Geoapify Places"},
            {"path": "/tinyfish", "agent": "TrendVoyage", "api": "TinyFish Search"},
            {"path": "/newsapi", "agent": "Pulse", "api": "NewsAPI", "live": True},
        ],
        "newsapi_configured": bool(settings.newsapi_key),
        "groq_configured": bool(settings.groq_api_key),
    }


@app.post(
    "/openweather",
    response_model=AgentResponse,
    summary="WeatherGuard",
    description="Weather forecast and packing tips via OpenWeather API.",
)
async def openweather(request: TripRequest) -> AgentResponse:
    return await run_weather_guard(request)


@app.post(
    "/restcountries",
    response_model=AgentResponse,
    summary="TerraFacts",
    description="Country facts and culture via REST Countries API.",
)
async def restcountries(request: TripRequest) -> AgentResponse:
    return await run_terrafacts(request)


@app.post(
    "/geoapify",
    response_model=AgentResponse,
    summary="Spotlight",
    description="Attractions and POIs near destination via Geoapify API.",
)
async def geoapify(request: TripRequest) -> AgentResponse:
    return await run_spotlight(request)


@app.post(
    "/tinyfish",
    response_model=AgentResponse,
    summary="TrendVoyage",
    description="Trending travel tips and itineraries via TinyFish Search API.",
)
async def tinyfish(request: TripRequest) -> AgentResponse:
    return await run_trendvoyage(request)


@app.post(
    "/newsapi",
    response_model=AgentResponse,
    summary="Pulse",
    description="Local news and events via NewsAPI.",
)
async def newsapi(request: TripRequest) -> AgentResponse:
    return await run_pulse(request)