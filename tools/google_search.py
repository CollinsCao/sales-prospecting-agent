"""
General-purpose web search tool.

Uses SerpAPI if SERPAPI_KEY is configured (higher quality, structured Google
results); otherwise falls back to DuckDuckGo's HTML endpoint, which requires
no API key so the project runs out of the box.
"""

import requests
from bs4 import BeautifulSoup

from config import config

TOOL_SCHEMA = {
    "name": "google_search",
    "description": (
        "Search the web for information about a person or company (news, "
        "press releases, funding announcements, product launches, job "
        "changes, etc.). Returns a list of result titles, snippets, and URLs."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query, e.g. 'Acme Robotics Series B funding'",
            },
            "num_results": {
                "type": "integer",
                "description": "Number of results to return (default 5, max 10)",
            },
        },
        "required": ["query"],
    },
}


def _search_serpapi(query: str, num_results: int) -> list[dict]:
    resp = requests.get(
        "https://serpapi.com/search.json",
        params={
            "q": query,
            "num": num_results,
            "api_key": config.SERPAPI_KEY,
            "engine": "google",
        },
        timeout=config.REQUEST_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    data = resp.json()
    results = []
    for item in data.get("organic_results", [])[:num_results]:
        results.append(
            {
                "title": item.get("title", ""),
                "snippet": item.get("snippet", ""),
                "url": item.get("link", ""),
            }
        )
    return results


def _search_duckduckgo(query: str, num_results: int) -> list[dict]:
    """Zero-key fallback using DuckDuckGo's HTML (non-JS) results page."""
    resp = requests.post(
        "https://html.duckduckgo.com/html/",
        data={"q": query},
        headers={"User-Agent": config.USER_AGENT},
        timeout=config.REQUEST_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    results = []
    for result in soup.select(".result")[:num_results]:
        title_el = result.select_one(".result__title a")
        snippet_el = result.select_one(".result__snippet")
        if not title_el:
            continue
        results.append(
            {
                "title": title_el.get_text(strip=True),
                "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
                "url": title_el.get("href", ""),
            }
        )
    return results


def google_search(query: str, num_results: int = 5) -> dict:
    """
    Execute a web search and return normalized results.

    Returns:
        {"query": str, "results": [{"title", "snippet", "url"}, ...]}
        or {"query": str, "results": [], "error": str} on failure.
    """
    num_results = max(1, min(num_results or 5, 10))
    try:
        if config.SERPAPI_KEY:
            results = _search_serpapi(query, num_results)
        else:
            results = _search_duckduckgo(query, num_results)
        return {"query": query, "results": results}
    except requests.RequestException as e:
        return {"query": query, "results": [], "error": f"search request failed: {e}"}
