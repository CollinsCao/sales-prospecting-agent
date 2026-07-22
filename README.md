# Sales Prospecting Agent

A multi-agent system, powered by the Claude API, that autonomously researches
potential customers across LinkedIn, company websites, and Google search, then
generates personalized outbound sales emails. Prospect profiles and generated
emails are persisted in PostgreSQL, with support for automated batch
processing via CSV import/export, all exposed as a RESTful Flask
microservice.

## Architecture

```
                       ┌─────────────────────┐
                       │   Flask REST API    │
                       │       (app.py)       │
                       └──────────┬───────────┘
                                  │
                       ┌──────────▼───────────┐
                       │   Orchestrator Agent  │
                       │  (agents/orchestrator) │
                       └──────────┬───────────┘
                     plans & delegates steps
              ┌───────────────────┼───────────────────┐
              ▼                                       ▼
   ┌─────────────────────┐                 ┌──────────────────────┐
   │   Research Agent     │                 │   Email Writer Agent  │
   │ (agents/research_...) │  prospect data  │ (agents/email_writer) │
   └──────────┬───────────┘ ───────────────►└──────────┬───────────┘
              │ tool calls                              │
   ┌──────────▼───────────┐                              │
   │  Tools:               │                              │
   │  - google_search      │                              │
   │  - linkedin_lookup    │                              │
   │  - website_scraper    │                              │
   └────────────────────────┘                              │
                                                            ▼
                                              ┌──────────────────────┐
                                              │      PostgreSQL       │
                                              │  prospects / emails    │
                                              └──────────────────────┘
```

Three cooperating agents, each a thin wrapper around the Claude Messages API
with its own tool set and system prompt:

- **Orchestrator Agent** — Owns the end-to-end workflow. Given a prospect
  (name, company, email, etc.), it plans the research and writing steps,
  invokes the Research Agent, hands the aggregated findings to the Email
  Writer Agent, and persists the results.
- **Research Agent** — Uses tool calling (function calling) to autonomously
  search Google, look up public LinkedIn information, and scrape company
  websites. It aggregates everything into a structured prospect profile
  (role, company summary, recent news, pain points, talking points).
- **Email Writer Agent** — Takes the structured research profile and drafts a
  short, personalized, non-generic outbound email plus a subject line.

## Project layout

```
sales-prospecting-agent/
├── app.py                     # Flask REST API entrypoint
├── config.py                  # Env-driven configuration
├── requirements.txt
├── schema.sql                 # Raw SQL schema (alternative to ORM migrations)
├── .env.example
├── agents/
│   ├── base_agent.py          # Shared Claude tool-use loop
│   ├── orchestrator.py        # Orchestrator Agent
│   ├── research_agent.py      # Research Agent
│   └── email_writer_agent.py  # Email Writer Agent
├── tools/
│   ├── google_search.py       # Google/web search tool
│   ├── linkedin_tool.py       # Public LinkedIn profile lookup tool
│   └── website_scraper.py     # Company website scraper tool
├── db/
│   ├── database.py            # SQLAlchemy engine/session setup
│   └── models.py              # Prospect / EmailDraft ORM models
├── batch/
│   └── batch_processor.py     # CSV batch import/export
├── data/
│   └── sample_prospects.csv   # Example input for batch mode
└── tests/
    └── test_agents.py         # Unit tests (mocked Claude + tool calls)
```

## Setup

1. **Clone & install dependencies**

   ```bash
   git clone <this-repo>
   cd sales-prospecting-agent
   python -m venv venv && source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables**

   ```bash
   cp .env.example .env
   # then edit .env and fill in:
   #   ANTHROPIC_API_KEY=sk-ant-...
   #   DATABASE_URL=postgresql://user:password@localhost:5432/prospecting
   #   SERPAPI_KEY=...            (optional, for real Google search results)
   ```

3. **Create the database**

   ```bash
   createdb prospecting
   psql prospecting -f schema.sql
   # or, if you prefer the ORM to create tables:
   python -c "from db.database import init_db; init_db()"
   ```

4. **Run the service**

   ```bash
   python app.py
   # Flask app runs on http://localhost:5000
   ```

## REST API

| Method | Endpoint                    | Description                                             |
|--------|------------------------------|----------------------------------------------------------|
| GET    | `/health`                    | Health check                                              |
| POST   | `/prospects`                 | Research + write an email for a single prospect           |
| GET    | `/prospects`                 | List all stored prospects                                  |
| GET    | `/prospects/<id>`             | Get a single prospect + its generated email                |
| POST   | `/batch/upload`               | Upload a CSV of prospects; processes each one asynchronously in a background thread |
| GET    | `/batch/<job_id>`              | Check status / progress of a batch job                     |
| GET    | `/batch/<job_id>/export`       | Download the results (prospects + emails) as CSV            |

### Example: research a single prospect

```bash
curl -X POST http://localhost:5000/prospects \
  -H "Content-Type: application/json" \
  -d '{
        "name": "Jane Doe",
        "company": "Acme Robotics",
        "title": "VP of Engineering",
        "company_website": "https://acme-robotics.example.com",
        "linkedin_url": "https://www.linkedin.com/in/janedoe-example"
      }'
```

Response:

```json
{
  "id": 1,
  "name": "Jane Doe",
  "company": "Acme Robotics",
  "research_summary": "...",
  "pain_points": ["...", "..."],
  "email_subject": "Quick question about Acme Robotics' deployment pipeline",
  "email_body": "Hi Jane, ..."
}
```

### Example: batch mode

```bash
curl -X POST http://localhost:5000/batch/upload \
  -F "file=@data/sample_prospects.csv"
# => {"job_id": "b3f1...", "total": 25, "status": "processing"}

curl http://localhost:5000/batch/b3f1.../export -o results.csv
```

## Tool use / agent design notes

- Each agent calls the Claude Messages API (`model=claude-sonnet-4-6` by
  default, configurable via `CLAUDE_MODEL`) with a `tools` array and loops
  on `stop_reason == "tool_use"`, executing the requested tool and feeding
  the `tool_result` back in, until the model returns a final text response.
- The **Research Agent**'s tools are:
  - `google_search(query)` — general web search (SerpAPI if configured,
    otherwise a DuckDuckGo HTML fallback so the project runs with zero paid
    keys).
  - `linkedin_lookup(profile_url_or_name)` — looks up **public** LinkedIn
    information via search rather than authenticated scraping, since
    LinkedIn's Terms of Service prohibit automated scraping of logged-in
    pages. Swap in an official LinkedIn API partner integration for
    production use.
  - `scrape_company_website(url)` — fetches and cleans the text of a
    company's website (about/product pages) for context.
- The **Email Writer Agent** has no tools — it's a pure generation step over
  the Research Agent's structured output, which keeps email content
  grounded in verified research rather than the model inventing details.
- The **Orchestrator** is itself a lightweight Claude call that decides
  whether enough information has been gathered or whether to ask the
  Research Agent to dig deeper (e.g., missing company data), then hands off
  to the Email Writer Agent. This keeps the pipeline agentic rather than a
  fixed, hardcoded sequence.

## Compliance note

LinkedIn and many company sites prohibit automated scraping in their Terms
of Service. This project defaults to search-engine-based public data
retrieval rather than logged-in scraping, and the `linkedin_tool.py` module
is written so you can swap in an authorized data provider (e.g., a
partner API) without changing the agent code. Review the ToS of any site
you point these tools at, and only process contact data you have a lawful
basis to use for outreach.

## Tests

```bash
pytest tests/ -v
```

Tests mock the Anthropic client and HTTP calls, so they run without network
access or an API key.

## License

MIT
