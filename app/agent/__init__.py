from flask import Blueprint

bp = Blueprint("agent", __name__, url_prefix="/assistant")

from . import routes  # noqa: E402,F401
