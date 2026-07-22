"""
Research Agent: given basic info about a prospect, autonomously uses
web search, LinkedIn lookup, and website scraping tools to build a
structured profile the Email Writer Agent can use.
"""

from __future__ import annotations

import json

from agents.base_agent import BaseAgent
from tools.google_search import google_search, TOOL_SCHEMA as GOOGLE_SEARCH_SCHEMA
from tools.linkedin_tool import linkedin_lookup, TOOL_SCHEMA as LINKEDIN_SCHEMA
from tools.website_scraper import (
    scrape_company_website,
    TOOL_SCHEMA as SCRAPER_SCHEMA,
)

SYSTEM_PROMPT = """\
You are the Research Agent in a sales prospecting pipeline. Given a
prospect's name, title, company, and any known URLs, your job is to gather
enough real, verifiable information to support a genuinely personalized
outbound email -- not generic filler.

Use your tools (google_search, linkedin_lookup, scrape_company_website) to
find:
- What the company actually does, and any recent news (funding, product
  launches, hiring, expansion, leadership changes).
- The prospect's role and likely responsibilities / priorities.
- 2-4 specific, plausible pain points this prospect's team might have that
  a sales conversation could address.
- 2-3 concrete talking points/hooks a salesperson could open with.

Call tools as many times as genuinely useful (but don't call the same tool
with the same arguments twice). When you have enough to work with, or you've
exhausted reasonable research avenues, respond with ONLY a JSON object
(no markdown fences, no commentary) matching this exact shape:

{
  "research_summary": "2-4 sentence plain-English summary of the company and prospect",
  "pain_points": ["...", "..."],
  "talking_points": ["...", "..."],
  "sources": ["url1", "url2", ...]
}
"""


class ResearchAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        self.system_prompt = SYSTEM_PROMPT
        self.register_tool(GOOGLE_SEARCH_SCHEMA, google_search)
        self.register_tool(LINKEDIN_SCHEMA, linkedin_lookup)
        self.register_tool(SCRAPER_SCHEMA, scrape_company_website)

    def research(self, prospect: dict) -> dict:
        """
        Args:
            prospect: dict with keys name, title, company, company_website,
                      linkedin_url (any may be empty/omitted).

        Returns:
            {
              "research_summary": str,
              "pain_points": [str, ...],
              "talking_points": [str, ...],
              "sources": [str, ...],
              "tool_calls": [...],   # trace, useful for debugging/logging
            }
            On failure to parse, returns a best-effort fallback with an
            "error" key describing what went wrong.
        """
        user_content = (
            "Research this prospect and return the JSON object described in "
            "your instructions:\n\n" + json.dumps(prospect, indent=2)
        )
        outcome = self.run(user_content)
        raw_text = outcome.get("final_text", "").strip()

        parsed = self._safe_parse_json(raw_text)
        if parsed is None:
            return {
                "research_summary": raw_text or "Research agent did not return usable output.",
                "pain_points": [],
                "talking_points": [],
                "sources": [],
                "tool_calls": outcome.get("tool_calls", []),
                "error": "Failed to parse structured JSON from research agent output.",
            }

        parsed.setdefault("pain_points", [])
        parsed.setdefault("talking_points", [])
        parsed.setdefault("sources", [])
        parsed["tool_calls"] = outcome.get("tool_calls", [])
        return parsed

    @staticmethod
    def _safe_parse_json(text: str):
        # Model sometimes wraps JSON in ```json ... ``` despite instructions;
        # strip fences defensively before parsing.
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:]
            cleaned = cleaned.strip()
        try:
            return json.loads(cleaned)
        except (json.JSONDecodeError, ValueError):
            return None
