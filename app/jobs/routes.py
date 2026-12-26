from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from ..extensions import db
from ..models import Candidate, Job, MatchResult
from ..models.job import JOB_STATUSES
from ..services.access import job_or_404, visible_candidates, visible_jobs, visible_matches
from ..services.dictionary import edu_dict, skills_dict
from ..services.job_analyzer import analyze_job
from ..utils.audit import log_activity
from ..utils.pagination import paginate
from .forms import JobForm

bp = Blueprint("jobs", __name__, url_prefix="/jobs")

SORTS = {"newest": Job.created_at.desc(), "title": Job.title.asc(), "deadline": Job.deadline.asc()}


def _split(text, sep=","):
    return [x.strip() for x in (text or "").replace("\n", sep).split(sep) if x.strip()]


def _apply(job: Job, form: JobForm):
    sd = skills_dict()
    for f in ("title", "department", "company", "description", "location", "employment_type", "salary_range", "status"):
        setattr(job, f, (getattr(form, f).data or "").strip() or None)
    job.min_experience_years = form.min_experience_years.data
    job.required_education_level = form.required_education_level.data or None
    job.required_education_field = (form.required_education_field.data or "").strip() or None
    job.required_certifications = [c.strip() for c in (form.required_certifications.data or "").splitlines() if c.strip()]
    job.vacancies = form.vacancies.data or 1
    job.deadline = form.deadline.data
    req = sd.normalize_list(_split(form.required_skills.data))
    req_l = {r.lower() for r in req}
    pref = [p for p in sd.normalize_list(_split(form.preferred_skills.data)) if p.lower() not in req_l]
    job.set_skills(req, pref)
    job.embedding, job.embedding_hash = None, None


@bp.route("/")
@login_required
def index():
    q = visible_jobs()
    term = request.args.get("q", "").strip()
    if term:
        like = f"%{term}%"
        q = q.filter((Job.title.ilike(like)) | (Job.company.ilike(like)) | (Job.department.ilike(like)))
    st = request.args.get("status", "")
    if st in JOB_STATUSES:
        q = q.filter(Job.status == st)
    sort = request.args.get("sort", "newest")
    q = q.order_by(SORTS.get(sort, SORTS["newest"]), Job.id.desc())
    page = paginate(q, default=current_app.config["PAGE_SIZE"])
    counts = dict(db.session.query(MatchResult.job_id, func.count(MatchResult.id)).filter(
        MatchResult.job_id.in_([j.id for j in page.items] or [0]),
        MatchResult.candidate_id.in_(visible_candidates().with_entities(Candidate.id))).group_by(MatchResult.job_id).all())
    return render_template("jobs/list.html", page=page, counts=counts, statuses=JOB_STATUSES, sort=sort)


@bp.route("/analyze", methods=["POST"])
@login_required
def analyze():
    data = request.get_json(silent=True) or {}
    desc = (data.get("description") or "")[:12000]
    if len(desc.strip()) < 20:
        return jsonify(error="Enter a job description of at least 20 characters first."), 400
    res = analyze_job(desc, skills_dict(), edu_dict(), data.get("title", ""))
    return jsonify(res)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    form = JobForm()
    if form.validate_on_submit():
        job = Job(owner_id=current_user.id, description="")
        _apply(job, form)
        job.analysis = analyze_job(job.description, skills_dict(), edu_dict(), job.title)
        db.session.add(job)
        db.session.flush()
        log_activity("job_created", "job", job.id, job.title)
        db.session.commit()
        flash("Job created.", "success")
        return redirect(url_for("jobs.detail", jid=job.id))
    return render_template("jobs/form.html", form=form, job=None)


@bp.route("/<int:jid>")
@login_required
def detail(jid):
    job = job_or_404(jid)
    matches = visible_matches(job)
    n = matches.count()
    top = matches.order_by(MatchResult.final_score.desc()).limit(5).all()
    return render_template("jobs/detail.html", job=job, n_matches=n, top=top)


@bp.route("/<int:jid>/edit", methods=["GET", "POST"])
@login_required
def edit(jid):
    job = job_or_404(jid)
    form = JobForm()
    if request.method == "GET":
        for f in ("title", "department", "company", "description", "min_experience_years", "required_education_level",
                  "required_education_field", "location", "employment_type", "salary_range", "vacancies", "deadline", "status"):
            getattr(form, f).data = getattr(job, f)
        form.required_education_level.data = job.required_education_level or ""
        form.employment_type.data = job.employment_type or ""
        form.required_skills.data = ", ".join(job.required_skills)
        form.preferred_skills.data = ", ".join(job.preferred_skills)
        form.required_certifications.data = "\n".join(job.required_certifications or [])
    if form.validate_on_submit():
        _apply(job, form)
        job.analysis = analyze_job(job.description, skills_dict(), edu_dict(), job.title)
        log_activity("job_edited", "job", job.id, job.title)
        db.session.commit()
        flash("Job updated. Re-run matching to refresh scores for the new requirements.", "success")
        return redirect(url_for("jobs.detail", jid=job.id))
    return render_template("jobs/form.html", form=form, job=job)


@bp.route("/<int:jid>/status", methods=["POST"])
@login_required
def set_status(jid):
    job = job_or_404(jid)
    st = request.form.get("status")
    if st not in JOB_STATUSES:
        abort(400)
    job.status = st
    log_activity("job_status", "job", job.id, f"{job.title} -> {st}")
    db.session.commit()
    flash(f"Job marked as {st}.", "success")
    return redirect(request.referrer or url_for("jobs.detail", jid=jid))


@bp.route("/<int:jid>/delete", methods=["POST"])
@login_required
def delete(jid):
    job = job_or_404(jid)
    log_activity("job_deleted", "job", job.id, job.title)
    db.session.delete(job)
    db.session.commit()
    flash("Job deleted together with its match results.", "success")
    return redirect(url_for("jobs.index"))
