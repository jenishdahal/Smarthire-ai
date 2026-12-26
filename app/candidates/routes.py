import io
import os

from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request, send_file, url_for)
from flask_login import current_user, login_required
from sqlalchemy import or_

from ..extensions import db
from ..matching.service import active_jobs_query, recommend_for_candidate
from ..models import ActivityLog, Candidate, CandidateSkill, Certification, Education, Experience, Job, Language, MatchResult, Skill
from ..services import candidate_service
from ..services.access import candidate_or_404, visible_candidates, visible_jobs
from ..services.dictionary import edu_dict, skills_dict
from ..utils.audit import log_activity
from ..utils.pagination import paginate
from ..utils.security import UploadError, safe_path
from .forms import CandidateForm, EDU_CHOICES, REVIEW_CHOICES

bp = Blueprint("candidates", __name__, url_prefix="/candidates")

SORTS = {"name": Candidate.full_name.asc(), "exp": Candidate.total_experience_years.desc(),
         "newest": Candidate.created_at.desc(), "oldest": Candidate.created_at.asc()}


@bp.route("/")
@login_required
def index():
    q = visible_candidates()
    term = request.args.get("q", "").strip()
    if term:
        like = f"%{term}%"
        q = q.filter(or_(Candidate.full_name.ilike(like), Candidate.email.ilike(like),
                         Candidate.id.in_(db.session.query(CandidateSkill.candidate_id).join(Skill).filter(Skill.name.ilike(like)))))
    skills = [s.strip() for s in request.args.get("skills", "").split(",") if s.strip()]
    for s in skills:  # ALL listed skills required
        canon = skills_dict().normalize(s) or s
        q = q.filter(Candidate.id.in_(db.session.query(CandidateSkill.candidate_id).join(Skill).filter(db.func.lower(Skill.name) == canon.lower())))
    min_exp = request.args.get("min_exp", type=float)
    if min_exp is not None:
        q = q.filter(Candidate.total_experience_years >= min_exp)
    edu = request.args.get("education", "")
    if edu:
        q = q.filter(Candidate.highest_education == edu)
    loc = request.args.get("location", "").strip()
    if loc:
        q = q.filter(Candidate.location.ilike(f"%{loc}%"))
    for arg, col in (("status", Candidate.review_status), ("processing", Candidate.processing_status)):
        v = request.args.get(arg, "")
        if v:
            q = q.filter(col == v)
    sort = request.args.get("sort", "newest")
    q = q.order_by(SORTS.get(sort, SORTS["newest"]), Candidate.id.desc())
    page = paginate(q, default=current_app.config["PAGE_SIZE"])
    return render_template("candidates/list.html", page=page, edu_choices=EDU_CHOICES, review_choices=REVIEW_CHOICES, sort=sort)


def _fill_related(c: Candidate, form: CandidateForm):
    # The form shows only some columns. Remember the hidden ones so unchanged rows keep them.
    old_exp = {(e.title or "", e.employer or "", e.start_date or "", e.end_date or ""): (e.years, e.description)
               for e in c.experience}
    old_level = {(e.degree or "", e.field or "", e.institution or "", e.year or ""): e.level for e in c.education}
    c.education.clear(); c.experience.clear(); c.certifications.clear(); c.languages.clear()
    db.session.flush()
    ed = edu_dict()
    for line in (form.education_text.data or "").splitlines():
        parts = [p.strip() for p in line.split("|")]
        if not any(parts):
            continue
        parts += [""] * (4 - len(parts))
        level = old_level.get(tuple(parts[:4])) or ed.detect_level(parts[0])
        c.education.append(Education(degree=parts[0][:200] or None, level=level, field=parts[1][:200] or None,
                                     institution=parts[2][:200] or None, year=parts[3][:20] or None))
    for line in (form.experience_text.data or "").splitlines():
        parts = [p.strip() for p in line.split("|")]
        if not any(parts):
            continue
        parts += [""] * (4 - len(parts))
        years, description = old_exp.get(tuple(parts[:4]), (None, None))
        c.experience.append(Experience(title=parts[0][:200] or None, employer=parts[1][:200] or None,
                                       start_date=parts[2][:30] or None, end_date=parts[3][:30] or None,
                                       years=years, description=description))
    for line in (form.certifications.data or "").splitlines():
        if line.strip():
            c.certifications.append(Certification(name=line.strip()[:250]))
    for n in (form.languages.data or "").split(","):
        if n.strip():
            c.languages.append(Language(name=n.strip()[:80]))


def _apply_form(c: Candidate, form: CandidateForm):
    c.full_name = (form.full_name.data or "").strip() or None
    c.email = (form.email.data or "").strip().lower() or None
    c.phone = (form.phone.data or "").strip() or None
    c.location = (form.location.data or "").strip() or None
    c.total_experience_years = form.total_experience_years.data
    c.highest_education = form.highest_education.data or None
    c.summary = (form.summary.data or "").strip() or None
    c.review_status = form.review_status.data
    c.set_skills(skills_dict().normalize_list([s for s in (form.skills.data or "").replace("\n", ",").split(",")]))
    _fill_related(c, form)
    if c.highest_education is None:  # derive from records when not set explicitly
        best = None
        for e in c.education:
            if e.level and (best is None or edu_dict().rank(e.level) > edu_dict().rank(best)):
                best = e.level
        c.highest_education = best
    c.manually_verified = True
    c.embedding, c.embedding_hash = None, None


def _email_taken(email, exclude_id=None):
    if not email:
        return None
    q = visible_candidates().filter(db.func.lower(Candidate.email) == email.lower())
    if exclude_id:
        q = q.filter(Candidate.id != exclude_id)
    return q.first()


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    form = CandidateForm()
    if form.validate_on_submit():
        email = (form.email.data or "").strip().lower()
        if _email_taken(email):
            form.email.errors.append("A candidate with this email already exists.")
        elif not (form.full_name.data or "").strip():
            form.full_name.errors.append("Name is required for a manually created candidate.")
        else:
            c = Candidate(owner_id=current_user.id, processing_status="manual")
            _apply_form(c, form)
            db.session.add(c)
            db.session.flush()
            log_activity("candidate_created", "candidate", c.id, f"manual entry: {c.display_name}")
            db.session.commit()
            flash("Candidate created.", "success")
            return redirect(url_for("candidates.detail", cid=c.id))
    return render_template("candidates/form.html", form=form, candidate=None)


@bp.route("/<int:cid>")
@login_required
def detail(cid):
    c = candidate_or_404(cid)
    job_ids = visible_jobs().with_entities(Job.id)
    history = (MatchResult.query.filter(MatchResult.candidate_id == c.id, MatchResult.job_id.in_(job_ids))
               .order_by(MatchResult.calculated_at.desc()).all())
    audit = ActivityLog.query.filter_by(entity_type="candidate", entity_id=c.id).order_by(ActivityLog.created_at.desc()).limit(10).all()
    return render_template("candidates/detail.html", c=c, history=history, audit=audit, review_choices=REVIEW_CHOICES)


@bp.route("/<int:cid>/edit", methods=["GET", "POST"])
@login_required
def edit(cid):
    c = candidate_or_404(cid)
    form = CandidateForm()
    if request.method == "GET":
        for f in ("full_name", "email", "phone", "location", "total_experience_years", "summary", "review_status"):
            getattr(form, f).data = getattr(c, f)
        form.skills.data = ", ".join(c.skill_names)
        form.education_text.data = "\n".join(" | ".join([e.degree or "", e.field or "", e.institution or "", e.year or ""]) for e in c.education)
        form.experience_text.data = "\n".join(" | ".join([e.title or "", e.employer or "", e.start_date or "", e.end_date or ""]) for e in c.experience)
        form.certifications.data = "\n".join(x.name for x in c.certifications)
        form.languages.data = ", ".join(x.name for x in c.languages)
        form.highest_education.data = c.highest_education or ""
    if form.validate_on_submit():
        email = (form.email.data or "").strip().lower()
        if _email_taken(email, c.id):
            form.email.errors.append("Another candidate already uses this email.")
        else:
            _apply_form(c, form)
            log_activity("candidate_edited", "candidate", c.id, f"profile verified/edited: {c.display_name}")
            db.session.commit()
            flash("Candidate profile saved. Extracted data is now marked as manually verified.", "success")
            return redirect(url_for("candidates.detail", cid=c.id))
    return render_template("candidates/form.html", form=form, candidate=c)


@bp.route("/<int:cid>/review", methods=["POST"])
@login_required
def set_review(cid):
    c = candidate_or_404(cid)
    v = request.form.get("review_status")
    if v not in dict(REVIEW_CHOICES):
        abort(400)
    c.review_status = v
    log_activity("candidate_review_status", "candidate", c.id, f"{c.display_name} -> {v}")
    db.session.commit()
    flash("Review status updated (a recruiter decision - the system never changes it automatically).", "success")
    return redirect(request.referrer or url_for("candidates.detail", cid=c.id))


@bp.route("/<int:cid>/delete", methods=["POST"])
@login_required
def delete(cid):
    c = candidate_or_404(cid)
    name = c.display_name
    log_activity("candidate_deleted", "candidate", c.id, name)
    candidate_service.delete_candidate(c)
    flash(f"Candidate '{name}' and their stored resume were permanently deleted.", "success")
    return redirect(url_for("candidates.index"))


@bp.route("/<int:cid>/resume")
@login_required
def download(cid):
    c = candidate_or_404(cid)
    try:
        path = safe_path(c.resume_stored_name)
    except UploadError:
        abort(404)
    if not path.exists():
        abort(404)
    log_activity("resume_downloaded", "candidate", c.id, c.resume_original_name)
    db.session.commit()
    return send_file(path, as_attachment=True, download_name=c.resume_original_name or path.name)


@bp.route("/<int:cid>/replace-resume", methods=["POST"])
@login_required
def replace_resume(cid):
    c = candidate_or_404(cid)
    f = request.files.get("resume")
    if not f or not f.filename:
        flash("Choose a PDF or DOCX file to upload.", "warning")
        return redirect(url_for("candidates.detail", cid=cid))
    ok, msg = candidate_service.replace_resume(c, f)
    log_activity("resume_replaced", "candidate", c.id, msg)
    db.session.commit()
    flash(msg, "success" if ok else "warning")
    return redirect(url_for("candidates.detail", cid=cid))


@bp.route("/<int:cid>/recommendations", methods=["GET", "POST"])
@login_required
def recommendations(cid):
    c = candidate_or_404(cid)
    jobs = active_jobs_query(visible_jobs()).all()
    job_ids = [j.id for j in jobs]
    existing = MatchResult.query.filter(MatchResult.candidate_id == c.id, MatchResult.job_id.in_(job_ids)).count() if job_ids else 0
    if request.method == "POST" or (jobs and existing < len(jobs)):
        if c.processing_status in ("parsed", "manual"):
            recommend_for_candidate(c, jobs, current_user.id)
            if request.method == "POST":
                log_activity("reverse_match_run", "candidate", c.id, f"{len(jobs)} active jobs scored")
                db.session.commit()
                flash("Recommendations recalculated.", "success")
        elif request.method == "POST":
            flash("This candidate has no parsed profile to match.", "warning")
    rows = []
    if job_ids:
        rows = (MatchResult.query.filter(MatchResult.candidate_id == c.id, MatchResult.job_id.in_(job_ids))
                .order_by(MatchResult.final_score.desc()).all())
    return render_template("candidates/recommendations.html", c=c, rows=rows, n_active=len(jobs))
