"""DB-aware matching: run, persist, rank, and recommend using the pure engine."""
from __future__ import annotations

import time

from flask import current_app

from ..extensions import db
from ..matching import engine
from ..matching.embeddings import get_backend
from ..models import Candidate, Job, MatchResult, utcnow
from .candidate_service import candidate_profile


def job_profile(job: Job) -> engine.JobProfile:
    return engine.JobProfile(
        title=job.title, description=job.description, required_skills=job.required_skills,
        preferred_skills=job.preferred_skills, min_experience_years=job.min_experience_years,
        required_education=job.required_education, education_field=job.education_field,
        required_certifications=list(job.required_certifications or []),
    )


def current_backend():
    cfg = current_app.config
    return get_backend(cfg.get("EMBEDDING_BACKEND", "auto"), cfg.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2"))


def _store(candidate: Candidate, job: Job, o: engine.MatchOutcome) -> MatchResult:
    row = MatchResult.query.filter_by(candidate_id=candidate.id, job_id=job.id).first()
    if row is None:
        row = MatchResult(candidate_id=candidate.id, job_id=job.id)
        db.session.add(row)
    row.skill_score, row.semantic_score = o.skill_score, o.semantic_score
    row.experience_score, row.education_score = o.experience_score, o.education_score
    row.final_score, row.tfidf_score = o.final_score, o.tfidf_score
    row.matched_skills, row.missing_required_skills = o.matched_skills, o.missing_required_skills
    row.related_skills, row.matched_preferred, row.missing_preferred = o.related_skills, o.matched_preferred, o.missing_preferred
    row.strengths, row.gaps, row.explanation, row.details = o.strengths, o.gaps, o.explanation, o.details
    row.algorithm_version, row.embedding_backend = o.algorithm_version, o.embedding_backend
    row.calculated_at = utcnow()
    return row


def run_match(candidate: Candidate, job: Job, persist: bool = True, backend=None) -> MatchResult:
    backend = backend or current_backend()
    outcome = engine.match(candidate_profile(candidate), job_profile(job), backend)
    if not persist:
        row = MatchResult(candidate_id=candidate.id, job_id=job.id)
        for attr, val in {
            "skill_score": outcome.skill_score, "semantic_score": outcome.semantic_score,
            "experience_score": outcome.experience_score, "education_score": outcome.education_score,
            "final_score": outcome.final_score, "tfidf_score": outcome.tfidf_score,
            "matched_skills": outcome.matched_skills, "missing_required_skills": outcome.missing_required_skills,
            "related_skills": outcome.related_skills, "matched_preferred": outcome.matched_preferred,
            "missing_preferred": outcome.missing_preferred, "strengths": outcome.strengths, "gaps": outcome.gaps,
            "explanation": outcome.explanation, "details": outcome.details,
            "algorithm_version": outcome.algorithm_version, "embedding_backend": outcome.embedding_backend,
        }.items():
            setattr(row, attr, val)
        return row
    return _store(candidate, job, outcome)


def rankable_candidates(user, limit: int | None = None):
    """Candidates the user may see that have usable data (OCR-needed/failed with no text are skipped)."""
    q = Candidate.query.filter(Candidate.status.in_(["processed", "manual"]))
    if not user.is_admin:
        q = q.filter(Candidate.created_by == user.id)
    return q.order_by(Candidate.id).limit(limit or current_app.config["MATCH_CANDIDATE_LIMIT"]).all()


def rank_candidates_for_job(job: Job, user, deadline: float | None = None, force: bool = False) -> list[MatchResult]:
    """Match every accessible candidate against the job, persist, and return sorted by final score desc."""
    backend = current_backend()
    rows = []
    existing = {r.candidate_id: r for r in MatchResult.query.filter_by(job_id=job.id).all()}
    for cand in rankable_candidates(user):
        if deadline and time.monotonic() > deadline:
            raise TimeoutError("Matching exceeded its time budget.")
        row = existing.get(cand.id)
        if (row is not None and not force and row.algorithm_version == engine.ALGORITHM_VERSION
                and row.embedding_backend == backend.name
                and row.calculated_at >= max(cand.updated_at, job.updated_at)):
            rows.append(row)  # result is still fresh
            continue
        rows.append(run_match(cand, job, True, backend))
    db.session.flush()
    return sort_results(rows)


def sort_results(rows):
    return sorted(rows, key=lambda r: (-r.final_score, -r.skill_score, r.candidate_id))


def recommend_jobs_for_candidate(candidate: Candidate, user, limit: int = 10, persist: bool = True) -> list[MatchResult]:
    """Match a candidate against ACTIVE jobs only (closed / paused / draft are never recommended)."""
    q = Job.query.filter(Job.status == "active")
    if not user.is_admin:
        q = q.filter(Job.created_by == user.id)
    backend = current_backend()
    rows = [run_match(candidate, j, persist, backend) for j in q.all()]
    if persist:
        db.session.flush()
    return sort_results(rows)[:limit]
