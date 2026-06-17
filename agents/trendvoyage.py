"""TrendVoyage Agent – trending activities, community tips, popular itineraries via TinyFish Search."""

import asyncio

import httpx

from core.config import get_settings
from core.groq_client import get_groq_client
from core.utils import TRENDVOYAGE_SYSTEM_PROMPT, build_error_response, fetch_json
from schemas.request import TripRequest
from schemas.response import AgentResponse, utc_now

TINYFISH_API_URL = "https://api.search.tinyfish.ai"
AGENT_NAME = "trendvoyage"


def _search_queries(destination: str, interests: str | None) -> list[str]:
    base = destination.strip()
    queries = [
        f"best travel tips {base} 2026",
        f"trending things to do itinerary {base}",
        f"hidden gems local recommendations {base}",
    ]
    if interests:
        queries.append(f"best {interests} in {base} travel guide")
    return queries


async def _search_tinyfish(client: httpx.AsyncClient, query: str, api_key: str) -> dict:
    return await fetch_json(
        client,
        TINYFISH_API_URL,
        headers={"X-API-Key": api_key},
        params={"query": query},
    )


def _compact_results(search_payload: dict, limit: int = 4) -> list[dict]:
    results = []
    for item in search_payload.get("results", [])[:limit]:
        results.append(
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "site": item.get("site_name"),
                "snippet": item.get("snippet"),
            }
        )
    return results


def _truncate(text: str | None, max_len: int = 160) -> str:
    if not text:
        return ""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 3] + "..."


def _build_llm_context(data_summary: dict) -> str:
    lines = [
        f"Queries: {', '.join(data_summary.get('queries', []))}",
        f"Unique results: {data_summary.get('total_unique_results', 0)}",
        "Top sources:",
    ]
    for idx, item in enumerate(data_summary.get("top_results", [])[:8], start=1):
        lines.append(
            f"{idx}. {_truncate(item.get('title'), 100)} | "
            f"{_truncate(item.get('site'), 40)} | "
            f"{_truncate(item.get('snippet'), 160)}"
        )
    return "\n".join(lines)


def _fallback_synthesis(destination: str, data_summary: dict) -> dict[str, str | list[str]]:
    top_results = data_summary.get("top_results", [])
    recommendations = [
        f"{item['title']} ({item['site']})"
        for item in top_results[:4]
        if item.get("title")
    ]
    tips = [
        item["snippet"]
        for item in top_results[:3]
        if item.get("snippet")
    ]
    insights = (
        f"TrendVoyage found {data_summary.get('total_unique_results', 0)} community and guide sources "
        f"for {destination}. Top discussions cover itineraries, local tips, and trending experiences."
    )
    return {
        "insights": insights,
        "recommendations": recommendations,
        "tips": tips,
    }


async def run_trendvoyage(request: TripRequest) -> AgentResponse:
    settings = get_settings()
    destination = request.destination.strip()

    if not settings.tinyfish_api_key:
        return build_error_response(
            AGENT_NAME,
            destination,
            "TINYFISH_API_KEY is not configured",
        )

    queries = _search_queries(destination, request.interests)

    try:
        async with httpx.AsyncClient() as client:
            search_tasks = [
                _search_tinyfish(client, query, settings.tinyfish_api_key) for query in queries
            ]
            search_results = await asyncio.gather(*search_tasks)

        all_hits: list[dict] = []
        seen_urls: set[str] = set()
        for payload in search_results:
            for hit in _compact_results(payload):
                url = hit.get("url") or ""
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    all_hits.append(hit)

        data_summary = {
            "queries": queries,
            "total_unique_results": len(all_hits),
            "top_results": all_hits[:10],
        }

        user_prompt = (
            f"Destination: {destination}\n"
            f"Interests: {request.interests or 'general travel'}\n"
            f"Budget: {request.budget or 'not specified'}\n"
            f"Dates: {request.dates or 'not specified'}\n\n"
            f"TinyFish search results:\n{_build_llm_context(data_summary)}"
        )

        groq = get_groq_client()
        if groq.available:
            try:
                synthesis = groq.synthesize(TRENDVOYAGE_SYSTEM_PROMPT, user_prompt)
            except Exception:
                synthesis = _fallback_synthesis(destination, data_summary)
        else:
            synthesis = _fallback_synthesis(destination, data_summary)

        model_label = (
            f"Groq {settings.groq_model} (reasoning={settings.groq_reasoning_effort})"
            if groq.available
            else "TinyFish only (no Groq key)"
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
            sources=["TinyFish Search API", model_label],
        )
    except httpx.HTTPStatusError as exc:
        return build_error_response(
            AGENT_NAME,
            destination,
            f"TinyFish API error: {exc.response.status_code}",
        )
    except Exception as exc:
        return build_error_response(AGENT_NAME, destination, str(exc))