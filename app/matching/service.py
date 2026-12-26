"""Database-aware matching: builds specs from ORM objects, caches embeddings, runs the pure engine,
persists MatchResult rows and records MatchRun operations."""
import time
from datetime import date

import numpy as np
from flask import current_app

from ..extensions import db
from ..models import Candidate, Job, MatchResult, MatchRun
from ..models.user import utcnow
from ..services.dictionary import skills_dict
from ..services.profile_text import text_hash
from . import engine
from .embeddings import get_embedder
from .tfidf import tfidf_similarities


def job_spec(job: Job) -> engine.JobSpec:
    return engine.JobSpec(title=job.title, required_skills=job.required_skills, preferred_skills=job.preferred_skills,
                          min_experience_years=job.min_experience_years, education_level=job.required_education_level,
                          education_field=job.required_education_field,
                          certifications=list(job.required_certifications or []))


def candidate_spec(c: Candidate) -> engine.CandidateSpec:
    return engine.CandidateSpec(
        skills=c.skill_names, experience_years=c.total_experience_years, education_level=c.highest_education,
        education_fields=[e.field for e in c.education if e.field], certifications=[x.name for x in c.certifications])


def _related_fn():
    sd = skills_dict()
    return lambda skill, pool: sd.related_to(skill, pool)


def embed_objects(objs, embedder):
    """Return list of vectors, using/refreshing the persisted embedding cache on each object."""
    vectors, todo, idx = [None] * len(objs), [], []
    for i, o in enumerate(objs):
        text = o.semantic_text()
        h = text_hash(text, embedder.name)
        if o.embedding and o.embedding_hash == h:
            vectors[i] = np.asarray(o.embedding, dtype=float)
        else:
            todo.append((o, text, h)); idx.append(i)
    if todo:
        enc = embedder.encode([t for _, t, _ in todo])
        for (o, _t, h), i, v in zip(todo, idx, enc):
            vectors[i] = np.asarray(v, dtype=float)
            o.embedding, o.embedding_hash = [round(float(x), 6) for x in v], h
    return vectors


def cosine(a, b):
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def _result_row(res: dict, candidate_id, job_id, run, model_name):
    row = MatchResult.query.filter_by(candidate_id=candidate_id, job_id=job_id).first()
    if row is None:
        row = MatchResult(candidate_id=candidate_id, job_id=job_id, skill_score=0, semantic_score=0,
                          experience_score=0, education_score=0, final_score=0)
        db.session.add(row)
    row.run_id = run.id if run else None
    for k in ("skill_score", "semantic_score", "experience_score", "education_score", "final_score",
              "matched_skills", "missing_skills", "related_skills", "strengths", "gaps", "explanation", "details"):
        setattr(row, k, res[k])
    row.algorithm_version = current_app.config["ALGORITHM_VERSION"]
    row.model_name = model_name
    row.calculated_at = utcnow()
    return row


def match_job(job: Job, candidates, user_id=None, kind="job_ranking"):
    """Score every candidate against one job; persist and return MatchResult rows ranked by score."""
    t0 = time.perf_counter()
    # A job is only ever scored against its owner's candidates, whoever starts the run.
    candidates = [c for c in candidates if job.owner_id is None or c.owner_id == job.owner_id]
    emb = get_embedder(current_app.config)
    run = MatchRun(kind=kind, job_id=job.id, user_id=user_id, model_name=emb.name)
    db.session.add(run); db.session.flush()
    if not candidates:
        run.pairs_scored, run.average_score, run.runtime_ms = 0, None, 0
        db.session.commit()
        return []
    jv = embed_objects([job], emb)[0]
    cvs = embed_objects(candidates, emb)
    tfidf = tfidf_similarities(job.semantic_text(), [c.semantic_text() for c in candidates])
    js, rel = job_spec(job), _related_fn()
    results = []
    for c, cv, tf in zip(candidates, cvs, tfidf):
        r = engine.score_pair(js, candidate_spec(c), cosine(jv, cv), rel, tfidf=round(tf, 4))
        r["candidate_id"] = c.id
        results.append(r)
    ranked = engine.rank(results)
    rows = [_result_row(r, r["candidate_id"], job.id, run, emb.name) for r in ranked]
    run.pairs_scored = len(rows)
    run.average_score = round(sum(r["final_score"] for r in ranked) / len(ranked), 2)
    run.runtime_ms = round((time.perf_counter() - t0) * 1000, 1)
    db.session.commit()
    return rows


def active_jobs_query(base_query):
    return base_query.filter(Job.status == "active").filter((Job.deadline.is_(None)) | (Job.deadline >= date.today()))


def recommend_for_candidate(candidate: Candidate, jobs, user_id=None):
    """Reverse matching: compare one candidate with the supplied (active) jobs."""
    t0 = time.perf_counter()
    jobs = [j for j in jobs if j.owner_id is None or j.owner_id == candidate.owner_id]
    emb = get_embedder(current_app.config)
    run = MatchRun(kind="reverse", candidate_id=candidate.id, user_id=user_id, model_name=emb.name)
    db.session.add(run); db.session.flush()
    if not jobs:
        run.pairs_scored, run.runtime_ms = 0, 0
        db.session.commit()
        return []
    cv = embed_objects([candidate], emb)[0]
    jvs = embed_objects(jobs, emb)
    tfidf = tfidf_similarities(candidate.semantic_text(), [j.semantic_text() for j in jobs])
    cs, rel = candidate_spec(candidate), _related_fn()
    results = []
    for j, jv, tf in zip(jobs, jvs, tfidf):
        r = engine.score_pair(job_spec(j), cs, cosine(jv, cv), rel, tfidf=round(tf, 4))
        r["job_id"] = j.id
        r["candidate_id"] = candidate.id
        results.append(r)
    ranked = engine.rank(results)
    rows = [_result_row(r, candidate.id, r["job_id"], run, emb.name) for r in ranked]
    run.pairs_scored = len(rows)
    run.average_score = round(sum(r["final_score"] for r in ranked) / len(ranked), 2)
    run.runtime_ms = round((time.perf_counter() - t0) * 1000, 1)
    db.session.commit()
    return rows


def match_description(spec: engine.JobSpec, text: str, candidates, limit=10):
    """Ad-hoc matching of pasted job-description text (nothing persisted)."""
    candidates = list(candidates)
    emb = get_embedder(current_app.config)
    jv = emb.encode([text])[0]
    cvs = embed_objects(candidates, emb)
    db.session.commit()
    tfidf = tfidf_similarities(text, [c.semantic_text() for c in candidates])
    rel = _related_fn()
    out = []
    for c, cv, tf in zip(candidates, cvs, tfidf):
        r = engine.score_pair(spec, candidate_spec(c), cosine(jv, cv), rel, tfidf=round(tf, 4))
        r["candidate_id"] = c.id
        out.append(r)
    return engine.rank(out)[:limit]


def matchable_pool(user):
    from ..services.access import visible_candidates
    return visible_candidates(user).filter(Candidate.processing_status.in_(["parsed", "manual"])).all()


def ensure_job_matches(job: Job, user, force=False):
    """Return ranked MatchResult rows for the job, (re)computing when results are missing or stale."""
    pool = [c for c in matchable_pool(user) if job.owner_id is None or c.owner_id == job.owner_id]
    if not pool:
        return []
    stored = {r.candidate_id: r for r in MatchResult.query.filter(
        MatchResult.job_id == job.id, MatchResult.candidate_id.in_([c.id for c in pool])).all()}
    stale = force or len(stored) < len(pool) or any(
        r.calculated_at < (job.updated_at or r.calculated_at) or r.calculated_at < (r.candidate.updated_at or r.calculated_at)
        for r in stored.values())
    if stale:
        return match_job(job, pool, user.id, kind="agent" if not force else "job_ranking")
    return sorted(stored.values(), key=lambda r: (-r.final_score, -r.skill_score, engine.tie_key(r.candidate_id)))
