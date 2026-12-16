from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db, limiter
from ..models import Candidate
from ..services import candidate_service
from ..services.access import visible_candidates
from ..utils.audit import log_activity

bp = Blueprint("resumes", __name__, url_prefix="/resumes")


@bp.route("/upload", methods=["GET", "POST"])
@login_required
@limiter.limit("60 per hour", methods=["POST"])
def upload():
    if request.method == "POST":
        files = [f for f in request.files.getlist("resumes") if f and f.filename]
        wants_json = request.headers.get("X-Requested-With") == "fetch"
        if not files:
            if wants_json:
                return jsonify(results=[], error="No files received."), 400
            flash("Select at least one PDF or DOCX resume.", "warning")
            return redirect(url_for("resumes.upload"))
        results = [candidate_service.ingest_resume(f, current_user) for f in files[:25]]
        for r in results:
            log_activity("resume_uploaded", "candidate", r.get("candidate_id"), f"{r['filename']}: {r['status']}")
        db.session.commit()
        if wants_json:
            return jsonify(results=results)
        ok = sum(r["status"] == "ok" for r in results)
        flash(f"{ok} of {len(results)} resume(s) processed successfully. See details below.", "success" if ok else "warning")
        return render_template("resumes/upload.html", results=results, recent=_recent())
    return render_template("resumes/upload.html", results=None, recent=_recent())


def _recent():
    return visible_candidates().filter(Candidate.resume_stored_name.isnot(None)).order_by(Candidate.created_at.desc()).limit(10).all()
