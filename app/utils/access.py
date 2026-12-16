"""Ownership scoping and role decorators."""
from functools import wraps

from flask import abort
from flask_login import current_user, login_required

from ..extensions import db


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapper


def scoped(query, model, user=None):
    """Admins see everything; recruiters only the rows they own (``created_by``)."""
    user = user or current_user
    if user.is_admin:
        return query
    return query.filter(model.created_by == user.id)


def get_owned_or_404(model, obj_id, user=None):
    user = user or current_user
    obj = db.session.get(model, obj_id)
    if obj is None:
        abort(404)
    if not user.is_admin and obj.created_by != user.id:
        abort(404)  # do not reveal that the record exists
    return obj
