"""
Unit tests for the agent layer. All Anthropic API calls and outbound HTTP
requests are mocked, so these run offline without an API key.
"""

import json
from unittest.mock import patch, MagicMock

import pytest

from tools.google_search import google_search
from tools.website_scraper import scrape_company_website
from agents.research_agent import ResearchAgent
from agents.email_writer_agent import EmailWriterAgent


def _fake_text_response(text: str):
    """Builds a mock anthropic Message with stop_reason='end_turn' and one text block."""
    block = MagicMock()
    block.type = "text"
    block.text = text
    msg = MagicMock()
    msg.stop_reason = "end_turn"
    msg.content = [block]
    return msg


class TestGoogleSearch:
    @patch("tools.google_search.requests.post")
    def test_duckduckgo_fallback_parses_results(self, mock_post):
        html = """
        <div class="result">
          <a class="result__title" href="https://example.com/a">Example A</a>
          <a class="result__snippet">Some snippet text</a>
        </div>
        """
        mock_resp = MagicMock()
        mock_resp.text = html
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp

        result = google_search("acme robotics funding")
        assert result["query"] == "acme robotics funding"
        assert isinstance(result["results"], list)


class TestWebsiteScraper:
    @patch("tools.website_scraper.requests.get")
    def test_scrape_extracts_clean_text(self, mock_get):
        html = "<html><head><title>Acme</title></head><body><script>bad()</script><p>We build robots.</p></body></html>"
        mock_resp = MagicMock()
        mock_resp.text = html
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        result = scrape_company_website("https://acme.example.com")
        assert result["title"] == "Acme"
        assert "We build robots." in result["text"]
        assert "bad()" not in result["text"]

    @patch("tools.website_scraper.requests.get")
    def test_scrape_handles_request_failure(self, mock_get):
        import requests

        mock_get.side_effect = requests.RequestException("boom")
        result = scrape_company_website("https://broken.example.com")
        assert "error" in result


class TestResearchAgent:
    @patch("agents.base_agent.anthropic.Anthropic")
    def test_research_returns_parsed_json(self, mock_anthropic_cls):
        expected = {
            "research_summary": "Acme Robotics builds warehouse robots.",
            "pain_points": ["scaling fulfillment", "labor shortages"],
            "talking_points": ["recent Series B", "new SF warehouse"],
            "sources": ["https://acme.example.com"],
        }
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_text_response(json.dumps(expected))
        mock_anthropic_cls.return_value = mock_client

        agent = ResearchAgent()
        result = agent.research(
            {"name": "Jane Doe", "company": "Acme Robotics", "title": "VP Eng"}
        )
        assert result["research_summary"] == expected["research_summary"]
        assert result["pain_points"] == expected["pain_points"]

    @patch("agents.base_agent.anthropic.Anthropic")
    def test_research_handles_unparsable_output(self, mock_anthropic_cls):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_text_response("not json at all")
        mock_anthropic_cls.return_value = mock_client

        agent = ResearchAgent()
        result = agent.research({"name": "Jane Doe", "company": "Acme Robotics"})
        assert "error" in result


class TestEmailWriterAgent:
    @patch("agents.base_agent.anthropic.Anthropic")
    def test_write_email_returns_parsed_json(self, mock_anthropic_cls):
        expected = {
            "subject": "Quick question about Acme's fulfillment scaling",
            "body": "Hi Jane, ... [Your name]",
        }
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_text_response(json.dumps(expected))
        mock_anthropic_cls.return_value = mock_client

        agent = EmailWriterAgent()
        result = agent.write_email(
            {"name": "Jane Doe", "company": "Acme Robotics"},
            {
                "research_summary": "Acme builds warehouse robots.",
                "pain_points": ["scaling fulfillment"],
                "talking_points": ["Series B"],
            },
        )
        assert result["subject"] == expected["subject"]
        assert result["body"] == expected["body"]
