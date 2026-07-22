"""
LinkedIn research tool.

IMPORTANT: LinkedIn's Terms of Service prohibit automated scraping of
authenticated/logged-in pages. Rather than doing that, this tool retrieves
publicly indexed information via search-engine snippets (title + preview
text that search engines already show for public LinkedIn profile pages).
This keeps the project's default behavior ToS-compliant.

For production use with full profile data, replace `linkedin_lookup` with a
call to an authorized data provider (e.g. an official LinkedIn Talent/Sales
Navigator API partner, or a licensed enrichment provider such as Clearbit /
People Data Labs), keeping the same function signature so the agent code
above doesn't need to change.
"""

from tools.google_search import google_search

TOOL_SCHEMA = {
    "name": "linkedin_lookup",
    "description": (
        "Look up publicly available professional information about a person "
        "(current role, past roles, company, tenure) using their LinkedIn "
        "profile URL or their name + company. Only returns information that "
        "is already publicly indexed by search engines -- does not log in to "
        "LinkedIn or scrape authenticated pages."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "linkedin_url": {
                "type": "string",
                "description": "The person's public LinkedIn profile URL, if known",
            },
            "name": {
                "type": "string",
                "description": "The person's full name (used if no URL is provided)",
            },
            "company": {
                "type": "string",
                "description": "The person's current company (helps disambiguate common names)",
            },
        },
        "required": [],
    },
}


def linkedin_lookup(linkedin_url: str = "", name: str = "", company: str = "") -> dict:
    """
    Returns publicly indexed snippets about a person's LinkedIn presence.

    Returns:
        {"query_used": str, "results": [{"title", "snippet", "url"}, ...]}
    """
    if linkedin_url:
        query = f"site:linkedin.com/in {linkedin_url}"
    elif name and company:
        query = f'"{name}" "{company}" site:linkedin.com/in'
    elif name:
        query = f'"{name}" site:linkedin.com/in'
    else:
        return {
            "query_used": None,
            "results": [],
            "error": "Provide either linkedin_url or name (optionally with company).",
        }

    search_result = google_search(query, num_results=5)
    return {
        "query_used": query,
        "results": search_result.get("results", []),
        "error": search_result.get("error"),
    }
