"""WeatherGuard Agent – fast weather intel via OpenWeather free tier (2.5 API)."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import httpx

from core.config import get_settings
from core.groq_client import get_groq_client
from core.utils import WEATHER_GUARD_SYSTEM_PROMPT, build_error_response
from schemas.request import TripRequest
from schemas.response import AgentResponse, utc_now

AGENT_NAME = "weather_guard"
OW_GEO_URL = "https://api.openweathermap.org/geo/1.0/direct"
OW_WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
OW_FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"
WEATHER_TIMEOUT = 12.0


def _normalize_destination(destination: str) -> str:
    text = destination.strip()
    lowered = text.lower()
    for sep in (" for ", ","):
        if sep in lowered:
            text = text[: lowered.index(sep)]
            break
    return text.strip() or destination.strip()


def _weather_params(lat: float, lon: float, api_key: str) -> dict[str, str | float]:
    return {
        "lat": lat,
        "lon": lon,
        "units": "metric",
        "lang": "en",
        "appid": api_key,
    }


async def _geocode(client: httpx.AsyncClient, query: str, api_key: str) -> dict[str, Any]:
    response = await client.get(
        OW_GEO_URL,
        params={"q": query, "limit": 1, "appid": api_key},
        timeout=WEATHER_TIMEOUT,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        raise ValueError(f"Could not geocode destination: {query}")
    hit = results[0]
    return {
        "name": hit.get("name"),
        "country": hit.get("country"),
        "state": hit.get("state"),
        "lat": hit.get("lat"),
        "lon": hit.get("lon"),
    }


async def _get_json(
    client: httpx.AsyncClient,
    url: str,
    params: dict[str, str | float],
) -> dict:
    response = await client.get(url, params=params, timeout=WEATHER_TIMEOUT)
    response.raise_for_status()
    return response.json()


async def _fetch_weather(
    client: httpx.AsyncClient,
    lat: float,
    lon: float,
    api_key: str,
) -> tuple[dict, dict]:
    params = _weather_params(lat, lon, api_key)
    return await asyncio.gather(
        _get_json(client, OW_WEATHER_URL, params),
        _get_json(client, OW_FORECAST_URL, params),
    )


def _extract_current(payload: dict) -> dict[str, Any]:
    main = payload.get("main") or {}
    weather = (payload.get("weather") or [{}])[0]
    wind = payload.get("wind") or {}
    clouds = payload.get("clouds") or {}
    return {
        "temp_c": round(main.get("temp", 0), 1),
        "feels_like_c": round(main.get("feels_like", 0), 1),
        "humidity_pct": main.get("humidity"),
        "wind_speed_ms": round(wind.get("speed", 0), 1),
        "clouds_pct": clouds.get("all"),
        "visibility_m": payload.get("visibility"),
        "condition": weather.get("main"),
        "description": weather.get("description"),
    }


def _extract_daily(payload: dict, days: int = 5) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"temps": [], "pop": [], "descriptions": [], "conditions": []}
    )
    for row in payload.get("list") or []:
        dt = row.get("dt")
        if not dt:
            continue
        date_label = datetime.fromtimestamp(dt, tz=timezone.utc).strftime("%Y-%m-%d")
        main = row.get("main") or {}
        weather = (row.get("weather") or [{}])[0]
        buckets[date_label]["temps"].append(main.get("temp"))
        buckets[date_label]["pop"].append(row.get("pop") or 0)
        buckets[date_label]["descriptions"].append(weather.get("description"))
        buckets[date_label]["conditions"].append(weather.get("main"))

    forecast: list[dict[str, Any]] = []
    for date_label in sorted(buckets.keys())[:days]:
        bucket = buckets[date_label]
        temps = [t for t in bucket["temps"] if t is not None]
        forecast.append(
            {
                "date": date_label,
                "min_c": round(min(temps), 1) if temps else None,
                "max_c": round(max(temps), 1) if temps else None,
                "day_c": round(sum(temps) / len(temps), 1) if temps else None,
                "pop_pct": round(max(bucket["pop"]) * 100),
                "condition": bucket["conditions"][0] if bucket["conditions"] else None,
                "description": bucket["descriptions"][0] if bucket["descriptions"] else None,
            }
        )
    return forecast


def _build_data_summary(
    location: dict[str, Any],
    current_payload: dict,
    forecast_payload: dict,
) -> dict[str, Any]:
    place = ", ".join(
        part
        for part in [location.get("name"), location.get("state"), location.get("country")]
        if part
    )
    return {
        "location": place,
        "coordinates": {"lat": location.get("lat"), "lon": location.get("lon")},
        "timezone_offset_sec": current_payload.get("timezone"),
        "current": _extract_current(current_payload),
        "daily_forecast": _extract_daily(forecast_payload),
    }


def _build_llm_context(data_summary: dict[str, Any]) -> str:
    current = data_summary.get("current") or {}
    lines = [
        f"Location: {data_summary.get('location')}",
        (
            "Now: "
            f"{current.get('temp_c')}°C (feels {current.get('feels_like_c')}°C), "
            f"{current.get('description')}, humidity {current.get('humidity_pct')}%, "
            f"wind {current.get('wind_speed_ms')} m/s"
        ),
        "5-day outlook:",
    ]
    for day in data_summary.get("daily_forecast") or []:
        min_c = day.get("min_c")
        max_c = day.get("max_c")
        temp_range = (
            f"{min_c}–{max_c}°C"
            if min_c is not None and max_c is not None
            else f"{day.get('day_c')}°C"
        )
        lines.append(
            f"- {day.get('date')}: {temp_range}, {day.get('description')}, "
            f"rain chance {day.get('pop_pct')}%"
        )
    return "\n".join(lines)


def _fallback_synthesis(data_summary: dict[str, Any]) -> dict[str, str | list[str]]:
    current = data_summary.get("current") or {}
    daily = data_summary.get("daily_forecast") or []
    location = data_summary.get("location", "your destination")

    insights = (
        f"Current conditions in {location}: {current.get('temp_c')}°C, "
        f"{current.get('description')}. "
        f"Feels like {current.get('feels_like_c')}°C with {current.get('humidity_pct')}% humidity."
    )
    if daily:
        insights += f" {len(daily)}-day outlook loaded for packing and planning."

    return {
        "insights": insights,
        "recommendations": [
            f"{day['date']}: {day.get('description')} ({day.get('pop_pct')}% rain chance)"
            for day in daily[:5]
        ],
        "tips": _packing_tips(current, daily),
    }


def _packing_tips(current: dict, daily: list[dict]) -> list[str]:
    tips: list[str] = []
    if any((day.get("pop_pct") or 0) >= 50 for day in daily[:3]):
        tips.append("Rain likely soon — bring a compact umbrella or rain jacket.")
    if (current.get("temp_c") or 0) >= 30:
        tips.append("Heat alert — stay hydrated and plan outdoor sights for early morning.")
    if (current.get("temp_c") or 0) <= 10:
        tips.append("Cool conditions — pack layers and a light jacket.")
    if not tips:
        tips.append("Check conditions each morning before heading out.")
    return tips


async def run_weather_guard(request: TripRequest) -> AgentResponse:
    settings = get_settings()
    destination = request.destination.strip()
    query = _normalize_destination(destination)

    if not settings.openweather_api_key:
        return build_error_response(
            AGENT_NAME,
            destination,
            "OPENWEATHER_API_KEY is not configured",
        )

    try:
        async with httpx.AsyncClient() as client:
            location = await _geocode(client, query, settings.openweather_api_key)
            current_payload, forecast_payload = await _fetch_weather(
                client,
                float(location["lat"]),
                float(location["lon"]),
                settings.openweather_api_key,
            )

        data_summary = _build_data_summary(location, current_payload, forecast_payload)
        user_prompt = (
            f"Destination: {destination}\n"
            f"Travel dates: {request.dates or 'not specified'}\n"
            f"Interests: {request.interests or 'general travel'}\n\n"
            f"OpenWeather free tier data:\n{_build_llm_context(data_summary)}"
        )

        groq = get_groq_client()
        if groq.available:
            try:
                synthesis = groq.synthesize(WEATHER_GUARD_SYSTEM_PROMPT, user_prompt)
            except Exception:
                synthesis = _fallback_synthesis(data_summary)
        else:
            synthesis = _fallback_synthesis(data_summary)

        model_label = (
            f"Groq {settings.groq_model} (reasoning={settings.groq_reasoning_effort})"
            if groq.available
            else "OpenWeather only (no Groq key)"
        )
        return AgentResponse(
            agent=AGENT_NAME,
            status="success",
            timestamp=utc_now(),
            destination=destination,
            data_summary=data_summary,
            insights=str(synthesis.get("insights", "")),
            recommendations=[str(r) for r in synthesis.get("recommendations", [])],
            tips=[str(t) for t in synthesis.get("tips", [])],
            sources=["OpenWeather API 2.5 (free)", model_label],
        )
    except httpx.HTTPStatusError as exc:
        return build_error_response(
            AGENT_NAME,
            destination,
            f"OpenWeather API error: {exc.response.status_code}",
        )
    except Exception as exc:
        return build_error_response(AGENT_NAME, destination, str(exc))