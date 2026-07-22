"""
Company website scraper tool: fetches a URL and extracts clean, readable
text (stripping nav/scripts/styles) for the Research Agent to reason over.
"""

from __future__ import annotations

import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

from config import config

TOOL_SCHEMA = {
    "name": "scrape_company_website",
    "description": (
        "Fetch and extract the readable text content of a company's website "
        "page (e.g. homepage, About page, Products page) to learn what the "
        "company does, its positioning, and any stated priorities or pain "
        "points it's trying to solve for its customers."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The full URL to fetch, e.g. https://example.com/about",
            },
        },
        "required": ["url"],
    },
}

_MAX_CHARS = 6000  # keep tool_result payloads reasonably small for the model
_NOISE_TAGS = ["script", "style", "nav", "footer", "header", "noscript", "svg", "form"]


def _same_site_about_link(soup: BeautifulSoup, base_url: str) -> str | None:
    parsed_base = urlparse(base_url)
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True).lower()
        if any(k in text for k in ("about", "company", "who we are")):
            full = urljoin(base_url, href)
            if urlparse(full).netloc == parsed_base.netloc:
                return full
    return None


def scrape_company_website(url: str) -> dict:
    """
    Fetch a page and return cleaned text plus a discovered "About" link (if
    the caller wants to follow up with a second, more targeted fetch).

    Returns:
        {"url": str, "title": str, "text": str, "about_link": str|None}
        or {"url": str, "error": str} on failure.
    """
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": config.USER_AGENT},
            timeout=config.REQUEST_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
    except requests.RequestException as e:
        return {"url": url, "error": f"failed to fetch: {e}"}

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(_NOISE_TAGS):
        tag.decompose()

    title = soup.title.get_text(strip=True) if soup.title else ""
    text = " ".join(soup.get_text(separator=" ").split())
    about_link = _same_site_about_link(soup, url)

    return {
        "url": url,
        "title": title,
        "text": text[:_MAX_CHARS],
        "about_link": about_link,
    }
