"""Data-ownership scoping: admins see everything, recruiters see only records they own."""
from flask import abort
from flask_login import current_user

from ..extensions import db
from ..models import Candidate, Job, MatchResult


def visible_candidates(user=None):
    user = user or current_user
    q = Candidate.query
    return q if user.is_admin else q.filter(Candidate.owner_id == user.id)


def visible_jobs(user=None):
    user = user or current_user
    q = Job.query
    return q if user.is_admin else q.filter(Job.owner_id == user.id)


def visible_matches(job, user=None):
    """Match results of a job, limited to candidates the user is allowed to see."""
    ids = visible_candidates(user).with_entities(Candidate.id)
    return MatchResult.query.filter(MatchResult.job_id == job.id, MatchResult.candidate_id.in_(ids))


def candidate_or_404(cid, user=None):
    c = db.session.get(Candidate, cid)
    user = user or current_user
    if not c or (not user.is_admin and c.owner_id != user.id):
        abort(404)
    return c


def job_or_404(jid, user=None):
    j = db.session.get(Job, jid)
    user = user or current_user
    if not j or (not user.is_admin and j.owner_id != user.id):
        abort(404)
    return j
