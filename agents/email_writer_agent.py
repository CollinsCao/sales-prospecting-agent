"""
Email Writer Agent: pure generation step (no tools) that turns a structured
research profile into a short, personalized outbound sales email.
"""

from __future__ import annotations

import json

from agents.base_agent import BaseAgent

SYSTEM_PROMPT = """\
You are the Email Writer Agent in a sales prospecting pipeline. You will be
given a prospect's basic info and a structured research summary (company
context, pain points, talking points). Write ONE short, personalized cold
outbound email.

Rules:
- 90-140 words in the body. No fluff, no generic flattery ("I was really
  impressed by your company's amazing work...").
- Reference at least one specific, real detail from the research (a
  product, a piece of news, a stated priority) -- never invent facts not
  present in the research.
- Tie that detail to a concrete pain point and a light, low-pressure ask
  (e.g. "worth a 15-minute call?"), not a hard pitch.
- Plain, conversational tone. No corporate jargon, no exclamation points,
  no emojis.
- Sign off with "[Your name]" as a placeholder signature.

Respond with ONLY a JSON object (no markdown fences, no commentary) matching
this exact shape:

{
  "subject": "short, specific subject line (under 60 characters)",
  "body": "the full email body, including greeting and sign-off"
}
"""


class EmailWriterAgent(BaseAgent):
    def __init__(self):
        super().__init__()
        self.system_prompt = SYSTEM_PROMPT
        # No tools registered -- this agent only reasons over what it's given.

    def write_email(self, prospect: dict, research: dict) -> dict:
        """
        Args:
            prospect: dict with name, title, company, contact_email, etc.
            research: dict with research_summary, pain_points, talking_points.

        Returns:
            {"subject": str, "body": str} or, on parse failure,
            {"subject": "", "body": "", "error": str}
        """
        payload = {
            "prospect": {
                "name": prospect.get("name"),
                "title": prospect.get("title"),
                "company": prospect.get("company"),
            },
            "research": {
                "research_summary": research.get("research_summary"),
                "pain_points": research.get("pain_points", []),
                "talking_points": research.get("talking_points", []),
            },
        }
        user_content = (
            "Write the outbound email described in your instructions for "
            "this prospect:\n\n" + json.dumps(payload, indent=2)
        )
        outcome = self.run(user_content)
        raw_text = outcome.get("final_text", "").strip()

        parsed = self._safe_parse_json(raw_text)
        if parsed is None or "subject" not in parsed or "body" not in parsed:
            return {
                "subject": "",
                "body": raw_text,
                "error": "Failed to parse structured JSON from email writer output.",
            }
        return {"subject": parsed["subject"], "body": parsed["body"]}

    @staticmethod
    def _safe_parse_json(text: str):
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
