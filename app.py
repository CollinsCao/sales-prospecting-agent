"""
Flask REST microservice exposing the sales prospecting pipeline.

Run with:
    python app.py
or in production:
    gunicorn -w 4 -b 0.0.0.0:5000 app:app
"""

from flask import Flask, request, jsonify, Response

from config import config
from db.database import get_session, init_db
from db.models import Prospect
from agents.orchestrator import Orchestrator
from batch import batch_processor

app = Flask(__name__)
orchestrator = Orchestrator()


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/prospects", methods=["POST"])
def create_prospect():
    """Research a single prospect and generate a personalized email synchronously."""
    payload = request.get_json(silent=True) or {}
    if not payload.get("name") or not payload.get("company"):
        return jsonify({"error": "'name' and 'company' are required fields"}), 400

    result = orchestrator.process_prospect(payload)
    status_code = 201 if result.get("status") != "failed" else 422
    return jsonify(result), status_code


@app.route("/prospects", methods=["GET"])
def list_prospects():
    with get_session() as session:
        rows = session.query(Prospect).order_by(Prospect.id.desc()).limit(200).all()
        return jsonify([r.to_dict() for r in rows])


@app.route("/prospects/<int:prospect_id>", methods=["GET"])
def get_prospect(prospect_id):
    with get_session() as session:
        row = session.get(Prospect, prospect_id)
        if row is None:
            return jsonify({"error": "not found"}), 404
        return jsonify(row.to_dict())


@app.route("/batch/upload", methods=["POST"])
def batch_upload():
    """Accepts a multipart/form-data CSV upload under the 'file' field."""
    if "file" not in request.files:
        return jsonify({"error": "no file uploaded (expected form field 'file')"}), 400

    file = request.files["file"]
    try:
        prospects = batch_processor.parse_csv(file.stream)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    if not prospects:
        return jsonify({"error": "no valid rows found in CSV"}), 400

    job_id = batch_processor.start_batch_job(prospects)
    return jsonify({"job_id": job_id, "total": len(prospects), "status": "processing"}), 202


@app.route("/batch/<job_id>", methods=["GET"])
def batch_status(job_id):
    status = batch_processor.get_job_status(job_id)
    if status is None:
        return jsonify({"error": "unknown job_id"}), 404
    return jsonify({"job_id": job_id, **status})


@app.route("/batch/<job_id>/export", methods=["GET"])
def batch_export(job_id):
    status = batch_processor.get_job_status(job_id)
    if status is None:
        return jsonify({"error": "unknown job_id"}), 404

    csv_text = batch_processor.export_job_csv(job_id)
    return Response(
        csv_text,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=batch_{job_id}_results.csv"},
    )


if __name__ == "__main__":
    config.validate()
    init_db()
    app.run(host="0.0.0.0", port=config.FLASK_PORT, debug=(config.FLASK_ENV == "development"))
