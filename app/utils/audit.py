from flask import request
from flask_login import current_user

from ..extensions import db
from ..models import ActivityLog


def log_activity(action, entity_type=None, entity_id=None, details=None, user_id=None):
    try:
        uid = user_id if user_id is not None else (current_user.id if current_user and current_user.is_authenticated else None)
        ip = request.remote_addr if request else None
        db.session.add(ActivityLog(user_id=uid, action=action, entity_type=entity_type, entity_id=entity_id,
                                   details=(details or "")[:1000], ip_address=ip))
    except Exception:  # auditing must never break the request
        pass
