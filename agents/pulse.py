"""Pulse Agent – local news, events, current happenings, safety alerts via NewsAPI."""

import asyncio

import httpx

from core.config import get_settings
from core.groq_client import get_groq_client
from core.utils import PULSE_SYSTEM_PROMPT, build_error_response, fetch_json
from schemas.request import TripRequest
from schemas.response import AgentResponse, utc_now

NEWSAPI_EVERYTHING_URL = "https://newsapi.org/v2/everything"
AGENT_NAME = "pulse"


def _search_queries(destination: str, interests: str | None) -> list[str]:
    base = destination.strip()
    queries = [
        f"{base} travel tourism",
        f"{base} events festival",
        f"{base} safety alert news",
    ]
    if interests:
        queries.append(f"{base} {interests}")
    return queries[:3]


async def _fetch_news(client: httpx.AsyncClient, query: str, api_key: str) -> dict:
    payload = await fetch_json(
        client,
        NEWSAPI_EVERYTHING_URL,
        params={
            "q": query,
            "language": "en",
            "sortBy": "publishedAt",
            "pageSize": "5",
            "apiKey": api_key,
        },
    )
    if payload.get("status") == "error":
        raise ValueError(payload.get("message", "NewsAPI request failed"))
    return payload


def _compact_articles(payload: dict, limit: int = 5) -> list[dict]:
    articles = []
    for item in payload.get("articles", [])[:limit]:
        articles.append(
            {
                "title": item.get("title"),
                "source": (item.get("source") or {}).get("name"),
                "description": item.get("description"),
                "url": item.get("url"),
                "published_at": item.get("publishedAt"),
            }
        )
    return articles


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
        f"Unique articles: {data_summary.get('total_unique_articles', 0)}",
        "Recent headlines:",
    ]
    for idx, item in enumerate(data_summary.get("top_articles", [])[:10], start=1):
        lines.append(
            f"{idx}. {_truncate(item.get('title'), 100)} | "
            f"{_truncate(item.get('source'), 40)} | "
            f"{item.get('published_at', '')} | "
            f"{_truncate(item.get('description'), 160)}"
        )
    return "\n".join(lines)


def _fallback_synthesis(destination: str, data_summary: dict) -> dict[str, str | list[str]]:
    top_articles = data_summary.get("top_articles", [])
    recommendations = [
        f"{item['title']} ({item['source']})"
        for item in top_articles[:4]
        if item.get("title")
    ]
    tips = [
        item["description"]
        for item in top_articles[:3]
        if item.get("description")
    ]
    insights = (
        f"Pulse found {data_summary.get('total_unique_articles', 0)} recent news items for {destination}. "
        "Review headlines for local events, travel advisories, and happenings that may affect your trip."
    )
    return {
        "insights": insights,
        "recommendations": recommendations,
        "tips": tips,
    }


async def run_pulse(request: TripRequest) -> AgentResponse:
    settings = get_settings()
    destination = request.destination.strip()

    if not settings.newsapi_key:
        return build_error_response(
            AGENT_NAME,
            destination,
            "NEWSAPI_KEY is not configured — add your key from https://newsapi.org to .env",
        )

    queries = _search_queries(destination, request.interests)

    try:
        async with httpx.AsyncClient() as client:
            search_tasks = [
                _fetch_news(client, query, settings.newsapi_key) for query in queries
            ]
            search_results = await asyncio.gather(*search_tasks)

        all_articles: list[dict] = []
        seen_urls: set[str] = set()
        for payload in search_results:
            for article in _compact_articles(payload):
                url = article.get("url") or ""
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    all_articles.append(article)

        data_summary = {
            "queries": queries,
            "total_unique_articles": len(all_articles),
            "top_articles": all_articles[:12],
        }

        if not all_articles:
            return build_error_response(
                AGENT_NAME,
                destination,
                f"No recent news found for {destination}. Try a broader destination name.",
            )

        user_prompt = (
            f"Destination: {destination}\n"
            f"Interests: {request.interests or 'general travel'}\n"
            f"Budget: {request.budget or 'not specified'}\n"
            f"Dates: {request.dates or 'not specified'}\n\n"
            f"NewsAPI articles:\n{_build_llm_context(data_summary)}"
        )

        groq = get_groq_client()
        if groq.available:
            try:
                synthesis = groq.synthesize(PULSE_SYSTEM_PROMPT, user_prompt)
            except Exception:
                synthesis = _fallback_synthesis(destination, data_summary)
        else:
            synthesis = _fallback_synthesis(destination, data_summary)

        model_label = (
            f"Groq {settings.groq_model} (reasoning={settings.groq_reasoning_effort})"
            if groq.available
            else "NewsAPI only (no Groq key)"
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
            sources=["NewsAPI", model_label],
        )
    except httpx.HTTPStatusError as exc:
        return build_error_response(
            AGENT_NAME,
            destination,
            f"NewsAPI HTTP error: {exc.response.status_code}",
        )
    except Exception as exc:
        return build_error_response(AGENT_NAME, destination, str(exc))