"""
Batch processing: accepts a CSV of prospects, runs each one through the
Orchestrator (in a background thread so the upload request returns
immediately), tracks per-job progress in memory, and exports results back
to CSV.

Expected input CSV columns (header row required):
    name, title, company, company_website, linkedin_url, contact_email

Only `name` and `company` are strictly required per row; others may be blank.
"""

from __future__ import annotations

import csv
import io
import threading
import uuid

from agents.orchestrator import Orchestrator
from db.database import get_session
from db.models import Prospect

REQUIRED_COLUMNS = {"name", "company"}
OPTIONAL_COLUMNS = ["title", "company_website", "linkedin_url", "contact_email"]

# In-memory job registry: {job_id: {"total": int, "completed": int, "failed": int, "status": str}}
# For a production deployment, back this with Redis or the database instead
# of process memory so it survives restarts and works across multiple workers.
_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()


def parse_csv(file_stream) -> list[dict]:
    """Parses an uploaded CSV file stream into a list of prospect dicts."""
    text = file_stream.read()
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))

    if reader.fieldnames is None:
        raise ValueError("CSV appears to be empty or missing a header row.")

    missing = REQUIRED_COLUMNS - set(h.strip().lower() for h in reader.fieldnames)
    if missing:
        raise ValueError(f"CSV is missing required column(s): {', '.join(sorted(missing))}")

    rows = []
    for raw_row in reader:
        row = {k.strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        if not row.get("name") or not row.get("company"):
            continue  # skip incomplete rows rather than failing the whole batch
        rows.append({col: row.get(col, "") for col in ["name", "company"] + OPTIONAL_COLUMNS})
    return rows


def start_batch_job(prospects: list[dict]) -> str:
    """Kicks off background processing for a list of prospect dicts, returns a job_id."""
    job_id = uuid.uuid4().hex

    with _jobs_lock:
        _jobs[job_id] = {
            "status": "processing",
            "total": len(prospects),
            "completed": 0,
            "failed": 0,
        }

    thread = threading.Thread(
        target=_run_batch, args=(job_id, prospects), daemon=True
    )
    thread.start()
    return job_id


def _run_batch(job_id: str, prospects: list[dict]):
    orchestrator = Orchestrator()
    for prospect in prospects:
        try:
            result = orchestrator.process_prospect(prospect, batch_job_id=job_id)
            with _jobs_lock:
                if result.get("status") == "failed":
                    _jobs[job_id]["failed"] += 1
                else:
                    _jobs[job_id]["completed"] += 1
        except Exception:
            with _jobs_lock:
                _jobs[job_id]["failed"] += 1

    with _jobs_lock:
        _jobs[job_id]["status"] = "done"


def get_job_status(job_id: str) -> dict | None:
    with _jobs_lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None


def export_job_csv(job_id: str) -> str:
    """Returns CSV text of every prospect row tagged with this batch_job_id."""
    with get_session() as session:
        rows = (
            session.query(Prospect)
            .filter(Prospect.batch_job_id == job_id)
            .order_by(Prospect.id)
            .all()
        )
        data = [r.to_dict() for r in rows]

    output = io.StringIO()
    fieldnames = [
        "id", "name", "title", "company", "company_website", "linkedin_url",
        "contact_email", "status", "research_summary", "pain_points",
        "talking_points", "email_subject", "email_body", "error_message",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in data:
        row["pain_points"] = "; ".join(row.get("pain_points", []))
        row["talking_points"] = "; ".join(row.get("talking_points", []))
        writer.writerow(row)
    return output.getvalue()
