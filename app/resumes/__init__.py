from flask import Blueprint

bp = Blueprint("resumes", __name__, url_prefix="/resumes")

from . import routes  # noqa: E402,F401
