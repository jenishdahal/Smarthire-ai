import platform
import sys

import flask
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..auth.forms import UserEditForm, password_problem
from ..extensions import db
from ..models import ActivityLog, AgentConversation, Candidate, Job, MatchResult, User
from ..utils.audit import log_activity
from ..utils.pagination import paginate
from ..utils.security import admin_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/users")
@admin_required
def users():
    q = User.query
    term = request.args.get("q", "").strip()
    if term:
        q = q.filter((User.name.ilike(f"%{term}%")) | (User.email.ilike(f"%{term}%")))
    role = request.args.get("role", "")
    if role in ("admin", "recruiter"):
        q = q.filter(User.role == role)
    page = paginate(q.order_by(User.created_at.desc()), default=10)
    return render_template("admin/users.html", page=page)


@bp.route("/users/new", methods=["GET", "POST"])
@admin_required
def user_new():
    form = UserEditForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        problem = password_problem(form.password.data or "")
        if User.query.filter_by(email=email).first():
            form.email.errors.append("Email already in use.")
        elif problem:
            form.password.errors.append(problem)
        else:
            u = User(name=form.name.data.strip(), email=email, role=form.role.data)
            u.set_password(form.password.data)
            db.session.add(u); db.session.flush()
            log_activity("user_created", "user", u.id, f"{u.email} ({u.role})")
            db.session.commit()
            flash("User created.", "success")
            return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, user=None)


@bp.route("/users/<int:uid>/edit", methods=["GET", "POST"])
@admin_required
def user_edit(uid):
    u = db.get_or_404(User, uid)
    form = UserEditForm(obj=u) if request.method == "GET" else UserEditForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        other = User.query.filter(User.email == email, User.id != u.id).first()
        if other:
            form.email.errors.append("Email already in use.")
        elif u.id == current_user.id and form.role.data != "admin":
            form.role.errors.append("You cannot remove your own administrator role.")
        elif form.password.data and password_problem(form.password.data):
            form.password.errors.append(password_problem(form.password.data))
        else:
            u.name, u.email, u.role = form.name.data.strip(), email, form.role.data
            if form.password.data:
                u.set_password(form.password.data)
            log_activity("user_edited", "user", u.id, f"{u.email} ({u.role})")
            db.session.commit()
            flash("User updated.", "success")
            return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, user=u)


@bp.route("/users/<int:uid>/toggle", methods=["POST"])
@admin_required
def user_toggle(uid):
    u = db.get_or_404(User, uid)
    if u.id == current_user.id:
        flash("You cannot deactivate your own account.", "warning")
    else:
        u.is_active_account = not u.is_active_account
        log_activity("user_activated" if u.is_active_account else "user_deactivated", "user", u.id, u.email)
        db.session.commit()
        flash(f"{u.email} is now {'active' if u.is_active_account else 'deactivated'}.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/logs")
@admin_required
def logs():
    q = ActivityLog.query
    action = request.args.get("action", "").strip()
    if action:
        q = q.filter(ActivityLog.action == action)
    uid = request.args.get("user", type=int)
    if uid:
        q = q.filter(ActivityLog.user_id == uid)
    page = paginate(q.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()), default=20)
    actions = [a for (a,) in db.session.query(ActivityLog.action).distinct().order_by(ActivityLog.action).all()]
    return render_template("admin/logs.html", page=page, actions=actions, users=User.query.order_by(User.name).all())


@bp.route("/settings")
@admin_required
def settings():
    from ..matching.embeddings import get_embedder
    from ..services.resume_parser import get_nlp
    cfg = current_app.config
    try:
        emb = get_embedder(cfg).name
    except Exception as exc:
        emb = f"unavailable ({exc})"
    nlp = get_nlp(cfg["SPACY_MODEL"])
    uri = cfg["SQLALCHEMY_DATABASE_URI"]
    info = {
        "Application": "SmartHire AI", "Algorithm version": cfg["ALGORITHM_VERSION"],
        "Python": platform.python_version(), "Flask": flask.__version__, "Platform": platform.platform(),
        "Database engine": uri.split(":")[0].split("+")[0], "Embedding backend": emb,
        "spaCy model": cfg["SPACY_MODEL"] + (" (loaded)" if nlp else " (not installed - regex/section parsing only)"),
        "Upload limit": f"{cfg['MAX_UPLOAD_MB']} MB per file", "Allowed uploads": ", ".join(sorted(cfg["ALLOWED_EXTENSIONS"])),
        "Registration": "enabled" if cfg["ALLOW_REGISTRATION"] else "disabled",
        "Assistant mode": f"LLM provider: {cfg['LLM_PROVIDER']}" if cfg["LLM_PROVIDER"] and cfg["LLM_API_KEY"] else "Local rule-based agent (no LLM configured)",
        "Secure cookies": str(cfg["SESSION_COOKIE_SECURE"]),
    }
    counts = {"Users": User.query.count(), "Candidates": Candidate.query.count(), "Jobs": Job.query.count(),
              "Match results": MatchResult.query.count(), "Assistant conversations": AgentConversation.query.count(),
              "Activity log rows": ActivityLog.query.count()}
    return render_template("admin/settings.html", info=info, counts=counts)
