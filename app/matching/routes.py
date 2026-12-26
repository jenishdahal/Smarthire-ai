
import pandas as pd
from flask import Blueprint, abort, flash, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Candidate, Job, MatchResult, MatchRun
from ..services.access import candidate_or_404, job_or_404, visible_candidates, visible_jobs, visible_matches
from ..utils.audit import log_activity
from . import engine, service

bp = Blueprint("matching", __name__, url_prefix="/matching")


def matchable_candidates():
    return visible_candidates().filter(Candidate.processing_status.in_(["parsed", "manual"])).all()


@bp.route("/")
@login_required
def index():
    jobs = visible_jobs().order_by(Job.status.asc(), Job.created_at.desc()).all()
    runs = MatchRun.query
    if not current_user.is_admin:
        runs = runs.filter(MatchRun.user_id == current_user.id)
    return render_template("matching/index.html", jobs=jobs, runs=runs.order_by(MatchRun.created_at.desc()).limit(10).all(),
                           counts={j.id: visible_matches(j).count() for j in jobs})


def _csv_safe(value):
    """Stop spreadsheet programs from running a text cell as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _results(job, min_score=0):
    cand_ids = visible_candidates().with_entities(Candidate.id)
    q = (MatchResult.query.filter(MatchResult.job_id == job.id, MatchResult.candidate_id.in_(cand_ids),
                                  MatchResult.final_score >= min_score)
         )
    return sorted(q.all(), key=lambda r: (-r.final_score, -r.skill_score, engine.tie_key(r.candidate_id)))


@bp.route("/job/<int:jid>", methods=["GET"])
@login_required
def job_results(jid):
    job = job_or_404(jid)
    min_score = request.args.get("min_score", 0, type=float) or 0
    rows = _results(job, min_score)
    last = MatchRun.query.filter_by(job_id=job.id, kind="job_ranking").order_by(MatchRun.created_at.desc()).first()
    pool = visible_candidates().filter(Candidate.processing_status.in_(["parsed", "manual"])).count()
    return render_template("matching/results.html", job=job, rows=rows, last_run=last, pool=pool, min_score=min_score)


@bp.route("/job/<int:jid>/run", methods=["POST"])
@login_required
def run(jid):
    job = job_or_404(jid)
    cands = matchable_candidates()
    if not cands:
        flash("There are no parsed candidates to match yet. Upload resumes first.", "warning")
        return redirect(url_for("matching.job_results", jid=jid))
    rows = service.match_job(job, cands, current_user.id)
    log_activity("match_run", "job", job.id, f"{job.title}: {len(rows)} candidates scored")
    db.session.commit()
    flash(f"Matched {len(rows)} candidate(s) against '{job.title}'. Scores are decision-support estimates.", "success")
    return redirect(url_for("matching.job_results", jid=jid))


@bp.route("/job/<int:jid>/export.csv")
@login_required
def export_csv(jid):
    job = job_or_404(jid)
    rows = _results(job)
    df = pd.DataFrame([{k: _csv_safe(v) for k, v in {
        "Rank": i + 1, "Candidate": r.candidate.display_name, "Final %": r.final_score, "Skill": r.skill_score,
        "Semantic": r.semantic_score, "Experience": r.experience_score, "Education": r.education_score,
        "Matched skills": "; ".join(r.matched_skills or []), "Missing required skills": "; ".join(r.missing_skills or []),
        "Review status": r.candidate.review_status}.items()} for i, r in enumerate(rows)])
    log_activity("match_export", "job", job.id, f"{len(rows)} rows")
    db.session.commit()
    resp = make_response(df.to_csv(index=False))
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = f'attachment; filename="matches_job_{job.id}.csv"'
    return resp


@bp.route("/result/<int:rid>")
@login_required
def result(rid):
    r = db.session.get(MatchResult, rid)
    if not r:
        abort(404)
    candidate_or_404(r.candidate_id)
    job_or_404(r.job_id)
    return render_template("matching/explain.html", r=r, c=r.candidate, job=r.job)


@bp.route("/compare")
@login_required
def compare():
    job = job_or_404(request.args.get("job", type=int) or 0)
    ids = [int(x) for x in request.args.get("ids", "").split(",") if x.strip().isdigit()][:5]
    if len(ids) < 2:
        flash("Select at least two candidates to compare (maximum five).", "warning")
        return redirect(url_for("matching.job_results", jid=job.id))
    cands = [candidate_or_404(i) for i in ids]
    results = []
    for c in cands:
        r = MatchResult.query.filter_by(candidate_id=c.id, job_id=job.id).first()
        if r is None and c.processing_status in ("parsed", "manual"):
            service.match_job(job, [c], current_user.id, kind="job_ranking")
            r = MatchResult.query.filter_by(candidate_id=c.id, job_id=job.id).first()
        if r:
            results.append(r)
    results.sort(key=lambda r: -r.final_score)
    return render_template("matching/compare.html", job=job, results=results)
