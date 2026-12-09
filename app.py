"""Upload, review, and download a bibliography through a small Flask app."""

import atexit
import hashlib
import hmac
from io import BytesIO
import os
from pathlib import Path
import secrets

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.utils import secure_filename

from jobs import AnalysisJobs, QueueFull
from parser.bibtex_parser import BibtexReadError
from pipeline import PROJECT_DIR
from web_document import default_download, reference_details


def _local_secret(root):
    """Keep local browser sessions valid between restarts without requiring setup."""
    path = root / ".secret_key"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_text(encoding="utf-8")
    secret = secrets.token_hex(32)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(secret)
    return secret


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        ANALYSIS_DIR=os.environ.get("BIB_ANALYSIS_DIR", str(PROJECT_DIR / "output" / "analyses")),
        MAX_CONTENT_LENGTH=5 * 1024 * 1024 + 65536,
        MAX_FILE_BYTES=5 * 1024 * 1024,
        MAX_REFERENCES=int(os.environ.get("BIB_MAX_REFERENCES", "500")),
        MAX_PENDING_ANALYSES=int(os.environ.get("BIB_MAX_PENDING", "2")),
        RETENTION_SECONDS=int(os.environ.get("BIB_RETENTION_HOURS", "24")) * 3600,
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("BIB_COOKIE_SECURE", "").lower() == "true",
    )
    if test_config:
        app.config.update(test_config)
    jobs = AnalysisJobs(
        app.config["ANALYSIS_DIR"], max_pending=app.config["MAX_PENDING_ANALYSES"],
        retention_seconds=app.config["RETENTION_SECONDS"], max_bytes=app.config["MAX_FILE_BYTES"],
        max_references=app.config["MAX_REFERENCES"],
    )
    app.extensions["analysis_jobs"] = jobs
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = _local_secret(jobs.root)
    if not app.testing:
        atexit.register(jobs.shutdown)

    def owned_job(job_id):
        job = jobs.get(job_id, session.get("owner"))
        if job is None:
            abort(404)
        return job

    def verified_bytes(job, report, filename, hash_name):
        try:
            content = jobs.output_path(job).with_name(filename).read_bytes()
        except OSError:
            abort(409, description="The analysis files are unavailable. Please upload the file again.")
        if hashlib.sha256(content).hexdigest() != report["integrity"][hash_name]:
            abort(409, description="An analysis file changed. Please upload the file again.")
        return content

    def download_name(job):
        return (secure_filename(Path(job["filename"]).stem) or "references") + "-processed.bib"

    def review_document(job, report):
        original = verified_bytes(job, report, "original.bib", "input_sha256").decode("utf-8")
        processed = verified_bytes(job, report, "processed.bib", "output_sha256").decode("utf-8")
        return {"original": original, "processed": processed, "filename": download_name(job),
                "references": reference_details(original, processed, report["results"])}

    def upload_page(error=None, status=200):
        session.setdefault("owner", secrets.token_hex(16))
        session.setdefault("csrf_token", secrets.token_hex(32))
        return render_template("upload.html", error=error,
                               max_mb=app.config["MAX_FILE_BYTES"] // (1024 * 1024),
                               max_references=app.config["MAX_REFERENCES"],
                               retention_hours=app.config["RETENTION_SECONDS"] // 3600), status

    @app.get("/")
    def index():
        return upload_page()

    @app.post("/analyses")
    def submit_analysis():
        token = session.get("csrf_token")
        if not token or not hmac.compare_digest(token.encode(), request.form.get("csrf_token", "").encode()):
            return upload_page("The upload form expired. Please choose your file again.", 400)
        upload = request.files.get("file")
        if upload is None or not upload.filename:
            return upload_page("Choose a BibTeX file to analyze.", 400)
        try:
            job_id = jobs.submit(upload.stream, upload.filename, session["owner"])
        except (ValueError, BibtexReadError) as error:
            return upload_page(str(error), 400)
        except QueueFull as error:
            return upload_page(str(error), 503)
        return redirect(url_for("analysis", job_id=job_id), code=303)

    @app.get("/analyses/<job_id>")
    def analysis(job_id):
        job = owned_job(job_id)
        report = jobs.result(job)
        document = review_document(job, report) if report else None
        return render_template("analysis.html", job=job, report=report, document=document)

    @app.get("/analyses/<job_id>/status")
    def analysis_status(job_id):
        job = owned_job(job_id)
        return jsonify(status=job["status"], error=job.get("error"))

    @app.get("/analyses/<job_id>/download")
    def download(job_id):
        job = owned_job(job_id)
        report = jobs.result(job)
        if report is None:
            abort(409, description="The processed file is not available yet.")
        content = default_download(review_document(job, report))
        return send_file(BytesIO(content), as_attachment=True, download_name=download_name(job),
                         mimetype="application/x-bibtex", max_age=0)

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.errorhandler(413)
    def too_large(error):
        return upload_page("The upload is too large. Choose a smaller BibTeX file.", 413)

    @app.errorhandler(404)
    def missing_analysis(error):
        if request.path.endswith("/status"):
            return jsonify(error="This analysis is unavailable or has expired."), 404
        return upload_page("This analysis is unavailable or has expired. Upload your file to start again.", 404)

    @app.errorhandler(409)
    def unavailable_output(error):
        return upload_page(error.description, 409)

    @app.after_request
    def response_headers(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    return app
