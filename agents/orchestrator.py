"""
Orchestrator Agent: owns the end-to-end workflow for a single prospect.

It first asks a lightweight Claude call to sanity-check / plan the research
(mainly: decide whether we have enough seed info to research at all, and
whether a second research pass is warranted if the first pass came back
thin), then delegates to the Research Agent and Email Writer Agent in turn,
and persists the result to PostgreSQL.
"""

from __future__ import annotations

import json

import anthropic

from config import config
from agents.research_agent import ResearchAgent
from agents.email_writer_agent import EmailWriterAgent
from db.database import get_session
from db.models import Prospect, EmailDraft

PLANNER_SYSTEM_PROMPT = """\
You are the planning step of a sales prospecting pipeline's Orchestrator.
Given raw prospect input fields, decide:
1. Is there enough information (at minimum: a name and a company) to
   attempt research at all?
2. Should the Research Agent do a second, deeper pass if its first pass
   returned fewer than 2 pain_points or an empty sources list?

Respond with ONLY a JSON object (no markdown fences, no commentary):
{"can_research": true/false, "reason": "short explanation"}
"""


class Orchestrator:
    def __init__(self):
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.research_agent = ResearchAgent()
        self.email_writer_agent = EmailWriterAgent()

    def _plan(self, prospect: dict) -> dict:
        response = self.client.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=300,
            system=PLANNER_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": "Prospect input:\n" + json.dumps(prospect, indent=2),
                }
            ],
        )
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        try:
            if text.startswith("```"):
                text = text.strip("`")
                if text.lower().startswith("json"):
                    text = text[4:]
            return json.loads(text)
        except (json.JSONDecodeError, ValueError):
            # Fail open: if planning parse fails, just try to research anyway
            # as long as the bare minimum fields are present.
            return {
                "can_research": bool(prospect.get("name") and prospect.get("company")),
                "reason": "Planner response unparsable; falling back to minimum-field check.",
            }

    def process_prospect(self, prospect_input: dict, batch_job_id: str | None = None) -> dict:
        """
        Runs the full pipeline for one prospect and persists the result.

        Args:
            prospect_input: dict with name, title, company, company_website,
                             linkedin_url, contact_email.
            batch_job_id: optional batch job id to tag this row with.

        Returns:
            The persisted Prospect's dict representation (see
            Prospect.to_dict), including status and, on success, the
            generated email.
        """
        with get_session() as session:
            prospect_row = Prospect(
                name=prospect_input.get("name", ""),
                title=prospect_input.get("title"),
                company=prospect_input.get("company", ""),
                company_website=prospect_input.get("company_website"),
                linkedin_url=prospect_input.get("linkedin_url"),
                contact_email=prospect_input.get("contact_email"),
                status="pending",
                batch_job_id=batch_job_id,
            )
            session.add(prospect_row)
            session.flush()  # get an id assigned
            prospect_id = prospect_row.id

        plan = self._plan(prospect_input)
        if not plan.get("can_research", False):
            return self._mark_failed(
                prospect_id, plan.get("reason", "Insufficient information to research.")
            )

        try:
            with get_session() as session:
                row = session.get(Prospect, prospect_id)
                row.status = "researching"

            research = self.research_agent.research(prospect_input)

            if research.get("error"):
                return self._mark_failed(prospect_id, research["error"])

            with get_session() as session:
                row = session.get(Prospect, prospect_id)
                row.research_summary = research.get("research_summary", "")
                row.pain_points = research.get("pain_points", [])
                row.talking_points = research.get("talking_points", [])
                row.sources = research.get("sources", [])
                row.status = "researched"

            email = self.email_writer_agent.write_email(prospect_input, research)
            if email.get("error"):
                return self._mark_failed(prospect_id, email["error"])

            with get_session() as session:
                row = session.get(Prospect, prospect_id)
                row.email_draft = EmailDraft(subject=email["subject"], body=email["body"])
                row.status = "emailed"
                session.flush()
                result = row.to_dict()
            return result

        except Exception as e:  # noqa: BLE001 - top-level pipeline safety net
            return self._mark_failed(prospect_id, f"Unexpected pipeline error: {e}")

    @staticmethod
    def _mark_failed(prospect_id: int, reason: str) -> dict:
        with get_session() as session:
            row = session.get(Prospect, prospect_id)
            row.status = "failed"
            row.error_message = reason
            session.flush()
            return row.to_dict()
