"""Spotlight Agent – tourist attractions and POIs via Geoapify Places API."""

from __future__ import annotations

from typing import Any

import httpx

from core.config import get_settings
from core.groq_client import get_groq_client
from core.utils import SPOTLIGHT_SYSTEM_PROMPT, build_error_response
from schemas.request import TripRequest
from schemas.response import AgentResponse, utc_now

AGENT_NAME = "spotlight"
GEOAPIFY_GEOCODE_URL = "https://api.geoapify.com/v1/geocode/search"
GEOAPIFY_PLACES_URL = "https://api.geoapify.com/v2/places"
SEARCH_RADIUS_M = 8000
PLACES_LIMIT = 18
API_TIMEOUT = 12.0

INTEREST_CATEGORIES: dict[str, str] = {
    "food": "catering.restaurant,catering.cafe,catering.fast_food",
    "history": "entertainment.museum,tourism.sights,heritage",
    "museum": "entertainment.museum,tourism.sights",
    "nature": "leisure.park,natural,beach",
    "nightlife": "adult,entertainment",
    "shopping": "commercial.shopping_mall,commercial.marketplace",
}


def _normalize_destination(destination: str) -> str:
    text = destination.strip()
    lowered = text.lower()
    for sep in (" for ", ","):
        if sep in lowered:
            text = text[: lowered.index(sep)]
            break
    return text.strip() or destination.strip()


def _categories_for_interests(interests: str | None) -> str:
    if not interests:
        return "tourism.sights,entertainment.museum,catering.restaurant,leisure.park"

    matched: list[str] = []
    lowered = interests.lower()
    for keyword, categories in INTEREST_CATEGORIES.items():
        if keyword in lowered:
            matched.append(categories)

    if matched:
        return ",".join(matched)
    return "tourism.sights,entertainment.museum,catering.restaurant,leisure.park"


async def _geocode(client: httpx.AsyncClient, query: str, api_key: str) -> dict[str, Any]:
    response = await client.get(
        GEOAPIFY_GEOCODE_URL,
        params={"text": query, "limit": 1, "apiKey": api_key},
        timeout=API_TIMEOUT,
    )
    response.raise_for_status()
    features = response.json().get("features") or []
    if not features:
        raise ValueError(f"Could not geocode destination: {query}")

    props = features[0].get("properties") or {}
    lon, lat = features[0]["geometry"]["coordinates"]
    return {
        "name": props.get("city") or props.get("name") or query,
        "formatted": props.get("formatted"),
        "country": props.get("country"),
        "lat": lat,
        "lon": lon,
    }


async def _fetch_places(
    client: httpx.AsyncClient,
    lat: float,
    lon: float,
    categories: str,
    api_key: str,
) -> dict:
    response = await client.get(
        GEOAPIFY_PLACES_URL,
        params={
            "categories": categories,
            "filter": f"circle:{lon},{lat},{SEARCH_RADIUS_M}",
            "bias": f"proximity:{lon},{lat}",
            "limit": PLACES_LIMIT,
            "lang": "en",
            "apiKey": api_key,
        },
        timeout=API_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def _place_name(props: dict[str, Any]) -> str:
    return (
        props.get("name")
        or props.get("address_line1")
        or props.get("formatted")
        or "Unnamed place"
    )


def _compact_places(payload: dict) -> list[dict[str, Any]]:
    places: list[dict[str, Any]] = []
    for feature in payload.get("features") or []:
        props = feature.get("properties") or {}
        categories = props.get("categories") or []
        places.append(
            {
                "name": _place_name(props),
                "categories": categories[-2:] if len(categories) >= 2 else categories,
                "address": props.get("address_line2") or props.get("formatted"),
                "distance_m": props.get("distance"),
            }
        )
    return places


def _build_data_summary(
    location: dict[str, Any],
    places: list[dict[str, Any]],
    categories: str,
) -> dict[str, Any]:
    by_type: dict[str, list[str]] = {}
    for place in places:
        label = (place.get("categories") or ["general"])[-1]
        by_type.setdefault(label, []).append(place["name"])

    return {
        "location": location.get("formatted") or location.get("name"),
        "coordinates": {"lat": location.get("lat"), "lon": location.get("lon")},
        "search_categories": categories,
        "total_places": len(places),
        "places": places[:12],
        "by_category": {key: values[:4] for key, values in by_type.items()},
    }


def _build_llm_context(data_summary: dict[str, Any]) -> str:
    lines = [
        f"Location: {data_summary.get('location')}",
        f"Categories searched: {data_summary.get('search_categories')}",
        f"Places found: {data_summary.get('total_places')}",
        "Top POIs:",
    ]
    for place in data_summary.get("places") or []:
        cats = ", ".join(place.get("categories") or [])
        dist = place.get("distance_m")
        dist_label = f"{dist}m" if dist is not None else "n/a"
        lines.append(f"- {place.get('name')} [{cats}] · {dist_label}")
    return "\n".join(lines)


def _fallback_synthesis(data_summary: dict[str, Any]) -> dict[str, str | list[str]]:
    places = data_summary.get("places") or []
    location = data_summary.get("location", "your destination")
    by_category = data_summary.get("by_category") or {}

    insights = (
        f"Spotlight mapped {data_summary.get('total_places', 0)} points of interest near {location}. "
        f"Highlights span {len(by_category)} categories including sights, food, museums, and parks."
    )
    recommendations = [
        f"{name} ({category})"
        for category, names in by_category.items()
        for name in names[:2]
    ][:6]
    tips = [
        f"Visit {place['name']} — {', '.join(place.get('categories') or [])}"
        for place in places[:4]
    ]
    if not tips:
        tips.append("Try widening your search radius or adjusting interests for more POI matches.")

    return {
        "insights": insights,
        "recommendations": recommendations,
        "tips": tips,
    }


async def run_spotlight(request: TripRequest) -> AgentResponse:
    settings = get_settings()
    destination = request.destination.strip()
    query = _normalize_destination(destination)

    if not settings.geoapify_key:
        return build_error_response(
            AGENT_NAME,
            destination,
            "GEOAPIFY_KEY is not configured",
        )

    categories = _categories_for_interests(request.interests)

    try:
        async with httpx.AsyncClient() as client:
            location = await _geocode(client, query, settings.geoapify_key)
            places_payload = await _fetch_places(
                client,
                float(location["lat"]),
                float(location["lon"]),
                categories,
                settings.geoapify_key,
            )

        places = _compact_places(places_payload)
        data_summary = _build_data_summary(location, places, categories)
        user_prompt = (
            f"Destination: {destination}\n"
            f"Interests: {request.interests or 'general sightseeing'}\n"
            f"Budget: {request.budget or 'not specified'}\n\n"
            f"Geoapify POI data:\n{_build_llm_context(data_summary)}"
        )

        groq = get_groq_client()
        if groq.available:
            try:
                synthesis = groq.synthesize(SPOTLIGHT_SYSTEM_PROMPT, user_prompt)
            except Exception:
                synthesis = _fallback_synthesis(data_summary)
        else:
            synthesis = _fallback_synthesis(data_summary)

        model_label = (
            f"Groq {settings.groq_model} (reasoning={settings.groq_reasoning_effort})"
            if groq.available
            else "Geoapify only (no Groq key)"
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
            sources=["Geoapify Places API", model_label],
        )
    except httpx.HTTPStatusError as exc:
        return build_error_response(
            AGENT_NAME,
            destination,
            f"Geoapify API error: {exc.response.status_code}",
        )
    except Exception as exc:
        return build_error_response(AGENT_NAME, destination, str(exc))