"""TerraFacts Agent – country basics via REST Countries v5 (+ free city fallback)."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from core.config import get_settings
from core.groq_client import get_groq_client
from core.utils import TERRAFACTS_SYSTEM_PROMPT, build_error_response
from schemas.request import TripRequest
from schemas.response import AgentResponse, utc_now

AGENT_NAME = "terrafacts"
RC_BASE_URL = "https://api.restcountries.com/countries/v5"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
WIKIPEDIA_URL = "https://en.wikipedia.org/api/rest_v1/page/summary"
API_TIMEOUT = 12.0
NOMINATIM_HEADERS = {"User-Agent": "TravelAdvisor/0.1 (travel-intelligence)"}

RC_FIELDS = (
    "names.common,names.official,capitals,population,currencies,languages,"
    "region,subregion,borders,timezones,codes.alpha_2,demonyms,flag.emoji,"
    "cars.driving_side,memberships.un,memberships.eu,memberships.commonwealth,"
    "government_type,landlocked,continents,area,calling_codes"
)


def _normalize_destination(destination: str) -> str:
    text = destination.strip()
    lowered = text.lower()
    for sep in (" for ", ","):
        if sep in lowered:
            text = text[: lowered.index(sep)]
            break
    return text.strip() or destination.strip()


async def _resolve_country_name(client: httpx.AsyncClient, query: str) -> str:
    response = await client.get(
        NOMINATIM_URL,
        params={"q": query, "format": "json", "addressdetails": 1, "limit": 1},
        headers=NOMINATIM_HEADERS,
        timeout=API_TIMEOUT,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        raise ValueError(f"Could not resolve country for: {query}")

    address = results[0].get("address") or {}
    country = address.get("country")
    if country:
        return country

    display = results[0].get("display_name", "")
    if display:
        return display.split(",")[-1].strip()
    raise ValueError(f"Could not resolve country for: {query}")


async def _fetch_rest_country(
    client: httpx.AsyncClient,
    country_name: str,
    api_key: str,
) -> dict[str, Any]:
    encoded = quote(country_name)
    response = await client.get(
        f"{RC_BASE_URL}/names.common/{encoded}",
        params={"response_fields": RC_FIELDS},
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=API_TIMEOUT,
    )
    if response.status_code == 404:
        search = await client.get(
            f"{RC_BASE_URL}/name",
            params={"q": country_name, "limit": 1, "response_fields": RC_FIELDS},
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=API_TIMEOUT,
        )
        search.raise_for_status()
        objects = search.json().get("data", {}).get("objects") or []
        if not objects:
            raise ValueError(f"No REST Countries match for: {country_name}")
        return objects[0]

    response.raise_for_status()
    objects = response.json().get("data", {}).get("objects") or []
    if not objects:
        raise ValueError(f"No REST Countries data for: {country_name}")
    return objects[0]


async def _fetch_wikipedia_summary(client: httpx.AsyncClient, country_name: str) -> dict[str, Any]:
    response = await client.get(
        f"{WIKIPEDIA_URL}/{quote(country_name)}",
        headers=NOMINATIM_HEADERS,
        timeout=API_TIMEOUT,
    )
    if response.status_code in {404, 403}:
        return {}
    response.raise_for_status()
    return response.json()


def _compact_rest_country(raw: dict[str, Any], country_query: str) -> dict[str, Any]:
    names = raw.get("names") or {}
    capitals = [
        cap.get("name")
        for cap in (raw.get("capitals") or [])
        if isinstance(cap, dict) and cap.get("name")
    ]
    currencies = [
        f"{item.get('name')} ({item.get('code')})"
        for item in (raw.get("currencies") or [])
        if isinstance(item, dict)
    ]
    languages = [
        item.get("name")
        for item in (raw.get("languages") or [])
        if isinstance(item, dict) and item.get("name")
    ]
    memberships = raw.get("memberships") or {}
    cars = raw.get("cars") or {}
    area = raw.get("area") or {}

    return {
        "query": country_query,
        "country": names.get("common"),
        "official_name": names.get("official"),
        "capital": capitals[:3],
        "population": raw.get("population"),
        "region": raw.get("region"),
        "subregion": raw.get("subregion"),
        "continents": raw.get("continents") or [],
        "currencies": currencies[:4],
        "languages": languages[:6],
        "borders": raw.get("borders") or [],
        "timezones": (raw.get("timezones") or [])[:4],
        "calling_codes": (raw.get("calling_codes") or [])[:3],
        "driving_side": cars.get("driving_side"),
        "government_type": raw.get("government_type"),
        "landlocked": raw.get("landlocked"),
        "un_member": memberships.get("un"),
        "eu_member": memberships.get("eu"),
        "commonwealth": memberships.get("commonwealth"),
        "area_km2": area.get("kilometers"),
        "flag": (raw.get("flag") or {}).get("emoji"),
        "country_code": (raw.get("codes") or {}).get("alpha_2"),
    }


def _compact_wikipedia_fallback(
    country_name: str,
    wiki: dict[str, Any],
    *,
    query: str,
) -> dict[str, Any]:
    return {
        "query": query,
        "country": country_name,
        "official_name": country_name,
        "capital": [],
        "population": None,
        "region": None,
        "subregion": None,
        "continents": [],
        "currencies": [],
        "languages": [],
        "borders": [],
        "timezones": [],
        "calling_codes": [],
        "driving_side": None,
        "government_type": None,
        "landlocked": None,
        "un_member": None,
        "eu_member": None,
        "commonwealth": None,
        "area_km2": None,
        "flag": None,
        "country_code": None,
        "wikipedia_extract": wiki.get("extract"),
        "wikipedia_description": wiki.get("description"),
    }


def _build_llm_context(data_summary: dict[str, Any]) -> str:
    lines = [
        f"Resolved country: {data_summary.get('country')}",
        f"Official name: {data_summary.get('official_name')}",
        f"Capital(s): {', '.join(data_summary.get('capital') or []) or 'n/a'}",
        f"Population: {data_summary.get('population')}",
        f"Region: {data_summary.get('region')} / {data_summary.get('subregion')}",
        f"Currencies: {', '.join(data_summary.get('currencies') or [])}",
        f"Languages: {', '.join(data_summary.get('languages') or [])}",
        f"Borders: {', '.join(data_summary.get('borders') or [])}",
        f"Timezones: {', '.join(data_summary.get('timezones') or [])}",
        f"Driving side: {data_summary.get('driving_side')}",
        f"Government: {data_summary.get('government_type')}",
        f"UN member: {data_summary.get('un_member')}",
    ]
    if data_summary.get("wikipedia_extract"):
        lines.append(f"Wikipedia: {data_summary['wikipedia_extract'][:500]}")
    return "\n".join(lines)


def _fallback_synthesis(data_summary: dict[str, Any]) -> dict[str, str | list[str]]:
    country = data_summary.get("country", "this destination")
    insights = (
        f"{country} is in {data_summary.get('region') or 'the region shown above'}. "
        f"Capital: {', '.join(data_summary.get('capital') or ['see local guidance'])}. "
        f"Languages include {', '.join((data_summary.get('languages') or ['local languages'])[:3])}."
    )
    if data_summary.get("wikipedia_extract"):
        insights += f" {data_summary['wikipedia_extract'][:280]}"

    recommendations = [
        f"Currency: {cur}" for cur in (data_summary.get("currencies") or [])[:3]
    ] or [f"Research local currency and payment norms for {country}"]
    tips = [
        f"Driving is on the {data_summary.get('driving_side') or 'local'} side of the road.",
        f"Time zones: {', '.join((data_summary.get('timezones') or ['check locally'])[:2])}.",
        "Carry ID copies and check visa rules for your nationality before travel.",
    ]
    return {"insights": insights, "recommendations": recommendations, "tips": tips}


async def run_terrafacts(request: TripRequest) -> AgentResponse:
    settings = get_settings()
    destination = request.destination.strip()
    query = _normalize_destination(destination)

    try:
        async with httpx.AsyncClient() as client:
            country_name = await _resolve_country_name(client, query)

            if settings.restcountries_api_key:
                raw = await _fetch_rest_country(
                    client, country_name, settings.restcountries_api_key
                )
                data_summary = _compact_rest_country(raw, query)
                sources = ["REST Countries v5", "Nominatim (city→country)"]
            else:
                wiki = await _fetch_wikipedia_summary(client, country_name)
                data_summary = _compact_wikipedia_fallback(country_name, wiki, query=query)
                sources = [
                    "Nominatim + Wikipedia (free)",
                    "Add RESTCOUNTRIES_API_KEY for full country data",
                ]

            user_prompt = (
                f"Destination input: {destination}\n"
                f"Resolved country: {country_name}\n"
                f"Travel dates: {request.dates or 'not specified'}\n\n"
                f"Country intelligence:\n{_build_llm_context(data_summary)}"
            )

            groq = get_groq_client()
            if groq.available:
                try:
                    synthesis = groq.synthesize(TERRAFACTS_SYSTEM_PROMPT, user_prompt)
                except Exception:
                    synthesis = _fallback_synthesis(data_summary)
            else:
                synthesis = _fallback_synthesis(data_summary)

            if groq.available:
                sources.append(
                    f"Groq {settings.groq_model} (reasoning={settings.groq_reasoning_effort})"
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
                sources=sources,
            )
    except httpx.HTTPStatusError as exc:
        return build_error_response(
            AGENT_NAME,
            destination,
            f"Country data API error: {exc.response.status_code}",
        )
    except Exception as exc:
        return build_error_response(AGENT_NAME, destination, str(exc))