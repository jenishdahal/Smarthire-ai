from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required

from ..services.dashboard_service import build_dashboard

bp = Blueprint("dashboard", __name__)


@bp.route("/")
def root():
    return redirect(url_for("dashboard.index") if current_user.is_authenticated else url_for("auth.login"))


@bp.route("/dashboard")
@login_required
def index():
    return render_template("dashboard/index.html", d=build_dashboard(current_user))
