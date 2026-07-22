"""
Centralized, environment-driven configuration for the sales prospecting agent.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")

    DATABASE_URL = os.getenv(
        "DATABASE_URL",
        "postgresql://prospecting_user:password@localhost:5432/prospecting",
    )

    SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")

    FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
    FLASK_ENV = os.getenv("FLASK_ENV", "development")

    MAX_AGENT_ITERATIONS = int(os.getenv("MAX_AGENT_ITERATIONS", "6"))

    # HTTP client settings used by the scraping / search tools
    REQUEST_TIMEOUT_SECONDS = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "15"))
    USER_AGENT = os.getenv(
        "SCRAPER_USER_AGENT",
        "Mozilla/5.0 (compatible; SalesProspectingAgent/1.0; "
        "+https://github.com/your-username/sales-prospecting-agent)",
    )

    @classmethod
    def validate(cls):
        missing = []
        if not cls.ANTHROPIC_API_KEY:
            missing.append("ANTHROPIC_API_KEY")
        if missing:
            raise RuntimeError(
                f"Missing required environment variables: {', '.join(missing)}. "
                f"Copy .env.example to .env and fill them in."
            )


config = Config()
