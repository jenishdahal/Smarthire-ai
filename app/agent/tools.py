"""Approved, validated application tools the assistant may call. The agent can never run arbitrary
code, SQL or shell commands - it can only invoke functions registered here, with typed arguments."""
import re
from dataclasses import dataclass
from typing import Any, Callable

from flask import current_app
from sqlalchemy import or_

from ..extensions import db
from ..matching import engine
from ..matching import service as msvc
from ..models import Candidate, CandidateSkill, Job, MatchResult, Skill
from ..services.access import visible_candidates, visible_jobs
from ..services.dashboard_service import build_dashboard
from ..services.dictionary import edu_dict, skills_dict
from ..services.job_analyzer import analyze_job


class ToolError(Exception):
    pass


@dataclass
class Tool:
    name: str
    description: str
    params: dict          # name -> (type, required, description)
    fn: Callable


def _limit(v, default=10):
    cap = current_app.config["AGENT_QUERY_LIMIT"]
    try:
        v = int(v if v is not None else default)
    except (TypeError, ValueError):
        raise ToolError("limit must be a whole number")
    return max(1, min(v, cap))


def cand_row(c: Candidate):
    return {"id": c.id, "name": c.display_name, "experience_years": c.total_experience_years,
            "education": c.highest_education, "location": c.location, "skills": c.skill_names[:10],
            "review_status": c.review_status}


def job_row(j: Job):
    return {"id": j.id, "title": j.title, "company": j.company, "status": j.status, "location": j.location,
            "min_experience_years": j.min_experience_years, "required_skills": j.required_skills,
            "preferred_skills": j.preferred_skills, "deadline": j.deadline.isoformat() if j.deadline else None}


def match_row(r: MatchResult, with_candidate=True, with_job=False):
    d = {"result_id": r.id, "final_score": r.final_score, "skill_score": r.skill_score, "semantic_score": r.semantic_score,
         "experience_score": r.experience_score, "education_score": r.education_score,
         "matched_skills": r.matched_skills or [], "missing_skills": r.missing_skills or []}
    if with_candidate:
        d.update({"candidate_id": r.candidate_id, "name": r.candidate.display_name,
                  "experience_years": r.candidate.total_experience_years})
    if with_job:
        d.update({"job_id": r.job_id, "job_title": r.job.title})
    return d


def _job(user, job_id):
    j = visible_jobs(user).filter(Job.id == job_id).first() if job_id else None
    if not j:
        raise ToolError("Job not found or not accessible.")
    return j


def _cand(user, cid):
    c = visible_candidates(user).filter(Candidate.id == cid).first() if cid else None
    if not c:
        raise ToolError("Candidate not found or not accessible.")
    return c


# ----------------------------------------------------------------------------- tools
def search_candidates(user, skills=None, min_experience=None, location=None, education_level=None, query=None, limit=10):
    q = visible_candidates(user).filter(Candidate.processing_status.in_(["parsed", "manual"]))
    sd = skills_dict()
    for s in sd.normalize_list(skills or []):
        q = q.filter(Candidate.id.in_(db.session.query(CandidateSkill.candidate_id).join(Skill).filter(
            db.func.lower(Skill.name) == s.lower())))
    if min_experience is not None:
        q = q.filter(Candidate.total_experience_years >= float(min_experience))
    if location:
        q = q.filter(Candidate.location.ilike(f"%{location}%"))
    if education_level:
        need = edu_dict().rank(education_level)
        keys = [k for k in engine.LEVEL_RANK if engine.LEVEL_RANK[k] >= need]
        q = q.filter(Candidate.highest_education.in_(keys))
    if query:
        q = q.filter(or_(Candidate.full_name.ilike(f"%{query}%"), Candidate.id.in_(
            db.session.query(CandidateSkill.candidate_id).join(Skill).filter(Skill.name.ilike(f"%{query}%")))))
    total = q.count()
    rows = q.order_by(Candidate.total_experience_years.is_(None), Candidate.total_experience_years.desc(), Candidate.id).limit(_limit(limit)).all()
    return {"total": total, "candidates": [cand_row(c) for c in rows],
            "filters": {"skills": sd.normalize_list(skills or []), "min_experience": min_experience, "location": location}}


def get_candidate_profile(user, candidate_id=None, name=None):
    c = None
    if candidate_id:
        c = _cand(user, candidate_id)
    elif name:
        c = visible_candidates(user).filter(Candidate.full_name.ilike(f"%{name}%")).first()
    if not c:
        raise ToolError("Candidate not found or not accessible.")
    d = cand_row(c)
    d.update({"summary": c.summary, "education_records": [
        {"degree": e.degree, "field": e.field, "institution": e.institution, "year": e.year} for e in c.education],
        "experience_records": [{"title": e.title, "employer": e.employer, "start": e.start_date, "end": e.end_date} for e in c.experience],
        "certifications": [x.name for x in c.certifications], "languages": [x.name for x in c.languages],
        "all_skills": c.skill_names, "processing_status": c.processing_status, "verified": c.manually_verified})
    return d


def search_jobs(user, query=None, status=None, limit=10):
    q = visible_jobs(user)
    if status:
        q = q.filter(Job.status == status)
    if query:
        q = q.filter(or_(Job.title.ilike(f"%{query}%"), Job.department.ilike(f"%{query}%"), Job.company.ilike(f"%{query}%")))
    return {"total": q.count(), "jobs": [job_row(j) for j in q.order_by(Job.created_at.desc()).limit(_limit(limit)).all()]}


def analyze_job_requirements(user, job_id=None, description=None):
    if job_id:
        j = _job(user, job_id)
        return {"job": job_row(j), "analysis": analyze_job(j.description, skills_dict(), edu_dict(), j.title)}
    if description:
        return {"analysis": analyze_job(description[:12000], skills_dict(), edu_dict())}
    raise ToolError("Provide a job_id or a description.")


def run_matching(user, job_id=None, limit=10):
    j = _job(user, job_id)
    rows = msvc.ensure_job_matches(j, user, force=True)
    return {"job": job_row(j), "pool": len(rows), "results": [match_row(r) for r in rows[:_limit(limit)]]}


def rank_candidates(user, job_id=None, top_n=10, only_missing=False):
    j = _job(user, job_id)
    rows = msvc.ensure_job_matches(j, user)
    if only_missing:
        rows = [r for r in rows if r.missing_skills]
    return {"job": job_row(j), "pool": len(rows), "results": [match_row(r) for r in rows[:_limit(top_n)]]}


def explain_match(user, candidate_id=None, job_id=None):
    c = _cand(user, candidate_id)
    j = _job(user, job_id)
    r = MatchResult.query.filter_by(candidate_id=c.id, job_id=j.id).first()
    if r is None or r.calculated_at < (c.updated_at or r.calculated_at) or r.calculated_at < (j.updated_at or r.calculated_at):
        msvc.match_job(j, [c], user.id, kind="agent")
        r = MatchResult.query.filter_by(candidate_id=c.id, job_id=j.id).first()
    d = match_row(r, with_job=True)
    d.update({"strengths": r.strengths or [], "gaps": r.gaps or [], "explanation": r.explanation,
              "related_skills": r.related_skills or {}, "model": r.model_name, "algorithm": r.algorithm_version})
    return d


def recommend_jobs(user, candidate_id=None, limit=5):
    c = _cand(user, candidate_id)
    jobs = msvc.active_jobs_query(visible_jobs(user)).all()
    if c.processing_status not in ("parsed", "manual"):
        raise ToolError("This candidate has no parsed profile to match.")
    rows = msvc.recommend_for_candidate(c, jobs, user.id)
    return {"candidate": cand_row(c), "active_jobs": len(jobs),
            "results": [match_row(r, with_candidate=False, with_job=True) for r in rows[:_limit(limit, 5)]]}


def compare_candidates(user, job_id=None, candidate_ids=None):
    j = _job(user, job_id)
    ids = [int(i) for i in (candidate_ids or [])][:5]
    if len(ids) < 2:
        raise ToolError("Provide at least two candidate ids (maximum five) to compare.")
    out = []
    for cid in ids:
        c = _cand(user, cid)
        r = MatchResult.query.filter_by(candidate_id=c.id, job_id=j.id).first()
        if r is None:
            msvc.match_job(j, [c], user.id, kind="agent")
            r = MatchResult.query.filter_by(candidate_id=c.id, job_id=j.id).first()
        out.append(match_row(r))
    out.sort(key=lambda x: -x["final_score"])
    return {"job": job_row(j), "results": out}


def match_description(user, description=None, limit=10):
    if not description or len(description.strip()) < 20:
        raise ToolError("Provide a job description of at least 20 characters.")
    desc = description[:12000]
    a = analyze_job(desc, skills_dict(), edu_dict())
    spec = engine.JobSpec(required_skills=a["required_skills"], preferred_skills=a["preferred_skills"],
                          min_experience_years=a["min_experience_years"], education_level=a["education_level"],
                          education_field=a["education_field"], certifications=a["certifications"])
    pool = msvc.matchable_pool(user)
    ranked = msvc.match_description(spec, desc, pool, _limit(limit))
    names = {c.id: c for c in pool}
    return {"analysis": {k: a[k] for k in ("required_skills", "preferred_skills", "min_experience_years", "education_level")},
            "pool": len(pool), "results": [
                {"candidate_id": r["candidate_id"], "name": names[r["candidate_id"]].display_name,
                 "final_score": r["final_score"], "skill_score": r["skill_score"], "semantic_score": r["semantic_score"],
                 "experience_score": r["experience_score"], "education_score": r["education_score"],
                 "matched_skills": r["matched_skills"], "missing_skills": r["missing_skills"],
                 "experience_years": names[r["candidate_id"]].total_experience_years} for r in ranked]}


def dashboard_stats(user):
    d = build_dashboard(user)
    return {"stats": d["stats"], "job_stats": d["job_stats"], "score_distribution": dict(zip(d["chart"]["dist_labels"], d["chart"]["dist_values"]))}


def _t(name, desc, params, fn):
    return Tool(name, desc, params, fn)


TOOLS = {t.name: t for t in [
    _t("search_candidates", "Search candidates by skills, minimum experience, location, education, or name/skill text.",
       {"skills": ("list", False, "skill names (all required)"), "min_experience": ("float", False, "minimum years"),
        "location": ("str", False, ""), "education_level": ("str", False, "high_school|diploma|bachelor|master|phd (minimum)"),
        "query": ("str", False, "name or skill text"), "limit": ("int", False, "max rows (<=50)")}, search_candidates),
    _t("get_candidate_profile", "Retrieve a candidate's structured profile.",
       {"candidate_id": ("int", False, ""), "name": ("str", False, "")}, get_candidate_profile),
    _t("search_jobs", "Search or list jobs.", {"query": ("str", False, ""), "status": ("str", False, "draft|active|paused|closed"),
                                              "limit": ("int", False, "")}, search_jobs),
    _t("analyze_job_requirements", "Extract structured requirements from a stored job or pasted description.",
       {"job_id": ("int", False, ""), "description": ("str", False, "")}, analyze_job_requirements),
    _t("run_matching", "Recalculate hybrid matching of all candidates against a job.",
       {"job_id": ("int", True, ""), "limit": ("int", False, "")}, run_matching),
    _t("rank_candidates", "Rank candidates for a job (uses stored results, recomputes if stale).",
       {"job_id": ("int", True, ""), "top_n": ("int", False, ""), "only_missing": ("bool", False, "only candidates missing required skills")}, rank_candidates),
    _t("explain_match", "Explain the component scores of a candidate-job match.",
       {"candidate_id": ("int", True, ""), "job_id": ("int", True, "")}, explain_match),
    _t("recommend_jobs", "Recommend active jobs for a candidate (reverse matching).",
       {"candidate_id": ("int", True, ""), "limit": ("int", False, "")}, recommend_jobs),
    _t("compare_candidates", "Compare 2-5 candidates for one job.",
       {"job_id": ("int", True, ""), "candidate_ids": ("list", True, "2-5 candidate ids")}, compare_candidates),
    _t("match_description", "Find candidates matching a pasted job description (not saved).",
       {"description": ("str", True, ""), "limit": ("int", False, "")}, match_description),
    _t("dashboard_stats", "Retrieve dashboard statistics.", {}, dashboard_stats),
]}


def validate_args(tool: Tool, args: dict):
    if not isinstance(args, dict):
        raise ToolError("Tool arguments must be an object.")
    clean = {}
    unknown = set(args) - set(tool.params)
    if unknown:
        raise ToolError(f"Unknown argument(s) for {tool.name}: {', '.join(sorted(unknown))}")
    for name, (typ, required, _d) in tool.params.items():
        v = args.get(name)
        if v is None or v == "":
            if required:
                raise ToolError(f"Missing required argument '{name}' for {tool.name}.")
            continue
        try:
            if typ == "int":
                v = int(v)
            elif typ == "float":
                v = float(v)
            elif typ == "bool":
                v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes")
            elif typ == "list":
                if not isinstance(v, (list, tuple)):
                    raise ValueError
                v = list(v)[:20]
            else:
                v = str(v)[:12000]
        except (TypeError, ValueError):
            raise ToolError(f"Argument '{name}' must be of type {typ}.")
        if typ in ("int", "float") and v < 0:
            raise ToolError(f"Argument '{name}' must not be negative.")
        clean[name] = v
    if tool.name == "search_jobs" and clean.get("status") and clean["status"] not in ("draft", "active", "paused", "closed"):
        raise ToolError("Invalid job status.")
    if "education_level" in clean and clean["education_level"] not in engine.LEVEL_RANK:
        raise ToolError("Invalid education level.")
    return clean


def run_tool(user, name, args):
    tool = TOOLS.get(name)
    if tool is None:
        raise ToolError(f"'{name}' is not an approved tool.")
    clean = validate_args(tool, args or {})
    return tool.fn(user, **clean)
