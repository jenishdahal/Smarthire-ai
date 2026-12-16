"""Rule-based planner used when no LLM credentials are configured.

Maps a natural-language request to one or more approved tool calls. It performs real work through the
same tools as the LLM path; it just parses intent with deterministic rules. Unsupported requests get an
honest help message instead of a guessed answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from flask import current_app

from ..models import Candidate, Job
from ..services.skills import get_skill_dictionary
from ..utils.access import scoped

NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
             "ten": 10, "fifteen": 15, "twenty": 20}
_NUM = r"(\d+(?:\.\d+)?|" + "|".join(NUM_WORDS) + ")"

HELP_TEXT = (
    "I can run these approved actions on your data: find the top N candidates for a job; find candidates by skills "
    "and years of experience; explain a candidate's match score; show candidates missing required skills; "
    "recommend jobs for a candidate; compare the top candidates for a vacancy; summarize the candidate pool for a "
    "job; list jobs; analyze a job's requirements; show dashboard statistics. "
    "Name a job by title or '#id', and a candidate by name or '#id' (or pick them above the chat box)."
)


@dataclass
class Plan:
    steps: list[dict] = field(default_factory=list)
    clarification: str | None = None
    note: str | None = None  # e.g. "summary" post-processing hint
    context_updates: dict = field(default_factory=dict)


def _num(token: str) -> float:
    return float(NUM_WORDS.get(token.lower(), token))


def _tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9+#.]+", s.lower())


def resolve_job(text: str, user, ui_job_id, ctx_job_id):
    m = re.search(r"\bjob\s*#?\s*(\d+)\b|\bvacancy\s*#?\s*(\d+)\b", text, re.I)
    q = scoped(Job.query, Job, user)
    if m:
        job = q.filter(Job.id == int(m.group(1) or m.group(2))).first()
        return job, True
    msg_tokens = set(_tokens(text))
    best, best_len = None, 0
    for job in q.all():
        t = [w for w in _tokens(job.title) if w not in {"the", "a", "an", "and", "of", "-"}]
        if t and all(w in msg_tokens for w in t) and len(t) > best_len:
            best, best_len = job, len(t)
    if best:
        return best, True
    explicit_ref = bool(re.search(r"\b(this|the selected|selected|that|current) (job|vacancy|position|role)\b|"
                                  r"\b(this|the) job description\b", text, re.I))
    for jid in (ui_job_id, ctx_job_id):
        if jid:
            job = q.filter(Job.id == jid).first()
            if job:
                return job, explicit_ref
    return None, False


def resolve_candidate(text: str, user, ui_candidate_id, ctx_candidate_id):
    q = scoped(Candidate.query, Candidate, user)
    m = re.search(r"\bcandidate\s*#?\s*(\d+)\b|#(\d+)\b", text, re.I)
    if m:
        return q.filter(Candidate.id == int(m.group(1) or m.group(2))).first()
    low = text.lower()
    for c in q.filter(Candidate.full_name != "Unknown").all():
        name = c.full_name.lower()
        parts = name.split()
        if name in low or (len(parts) >= 2 and parts[0] in _tokens(low) and parts[-1] in _tokens(low)):
            return c
    for cid in (ui_candidate_id, ctx_candidate_id):
        if cid:
            c = q.filter(Candidate.id == cid).first()
            if c:
                return c
    return None


def _top_n(text: str, default: int) -> int:
    m = re.search(rf"\b(?:top|best|first)\s+{_NUM}\b", text, re.I)
    if m:
        return int(_num(m.group(1)))
    return default


def _min_years(text: str):
    for pat in (rf"at least {_NUM}\s*\+?\s*years?", rf"minimum (?:of )?{_NUM}\s*years?", rf"{_NUM}\s*\+\s*years?",
                rf"(?:more than|over) {_NUM}\s*years?", rf"{_NUM}\s*years?"):
        m = re.search(pat, text, re.I)
        if m:
            return _num(m.group(1))
    return None


def _job_list(user):
    jobs = scoped(Job.query, Job, user).order_by(Job.id.desc()).limit(8).all()
    return "; ".join(f"#{j.id} {j.title}" for j in jobs) or "no jobs exist yet"


def plan_request(message: str, user, ui: dict, ctx: dict) -> Plan:
    m = message.lower().strip()
    sd = get_skill_dictionary(current_app.config.get("SKILLS_CONFIG"))
    job, explicit_job = resolve_job(message, user, ui.get("job_id"), ctx.get("last_job_id"))
    cand = resolve_candidate(message, user, ui.get("candidate_id"), ctx.get("last_candidate_id"))
    upd = {}
    if job:
        upd["last_job_id"] = job.id
    if cand:
        upd["last_candidate_id"] = cand.id

    def need_job():
        return Plan(clarification=f"Which job do you mean? Available: {_job_list(user)}. "
                                  "Say the title or '#id', or select one above the chat box.")

    def need_cand():
        return Plan(clarification="Which candidate do you mean? Name them, use '#id', or select one above the chat box.")

    if not m:
        return Plan(clarification="Please type a request.")
    if re.search(r"\b(help|what can you do|capabilities)\b", m):
        return Plan(clarification=HELP_TEXT)
    if re.search(r"\b(dashboard|statistics|stats|overview)\b|how many (candidates|jobs|resumes)", m):
        return Plan([{"tool": "dashboard_stats", "args": {}}])

    if re.search(r"\b(show|list|display|what)\b.*\b(jobs?|vacanc\w+|positions|openings)\b", m) and "candidate" not in m:
        status = next((s for s in ("active", "draft", "paused", "closed") if s in m), None)
        return Plan([{"tool": "search_jobs", "args": {"status": status} if status else {}}])

    if re.search(r"\bexplain\b|\bwhy\b.*\b(score|match|%|percent|rank)", m):
        if not cand:
            return need_cand()
        if not explicit_job:  # try to find the job from the quoted percentage, else context / latest match
            from ..models import MatchResult

            pm = re.search(r"(\d+(?:\.\d+)?)\s*%", m)
            rows = MatchResult.query.filter_by(candidate_id=cand.id).order_by(MatchResult.calculated_at.desc()).all()
            if pm and rows:
                target = float(pm.group(1))
                hit = next((r for r in rows if abs(r.final_score - target) < 1.0), None)
                if hit:
                    job = hit.job
            if job is None and rows:
                job = rows[0].job
        if not job:
            return need_job()
        return Plan([{"tool": "explain_match", "args": {"candidate_id": cand.id, "job_id": job.id}}],
                    context_updates={"last_job_id": job.id, "last_candidate_id": cand.id})

    if re.search(r"\brecommend\b|suitable jobs?|jobs? (?:for|suit)|which jobs?", m) and "candidates for" not in m:
        if not cand:
            return need_cand()
        return Plan([{"tool": "recommend_jobs", "args": {"candidate_id": cand.id, "limit": _top_n(m, 5)}}],
                    context_updates=upd)

    if "compare" in m:
        ids = [int(x) for x in re.findall(r"#(\d+)", message)]
        if len(ids) >= 2:
            return Plan([{"tool": "compare_candidates", "args": {"candidate_ids": ids[:5], **({"job_id": job.id} if job else {})}}],
                        context_updates=upd)
        if not job:
            return need_job()
        n = max(2, min(_top_n(m, 5), 5))
        return Plan([{"tool": "rank_candidates", "args": {"job_id": job.id, "limit": n}},
                     {"tool": "compare_candidates", "args": {"candidate_ids": "$prev.candidate_ids", "job_id": job.id}}],
                    context_updates=upd)

    if "summar" in m:
        if not job:
            return need_job()
        return Plan([{"tool": "rank_candidates", "args": {"job_id": job.id, "limit": 5}}], note="summary",
                    context_updates=upd)

    if "missing" in m and re.search(r"skill|requirement", m):
        if not job:
            return need_job()
        return Plan([{"tool": "rank_candidates", "args": {"job_id": job.id, "limit": _top_n(m, 20),
                                                          "only_missing_required": True}}], context_updates=upd)

    if re.search(r"\banaly[sz]e\b", m) and re.search(r"job|requirement|vacanc", m):
        if not job:
            return need_job()
        return Plan([{"tool": "analyze_job", "args": {"job_id": job.id}}], context_updates=upd)

    skills = sd.extract(re.sub(r"\b(for|the)\b.*\bjob\b", "", message, flags=re.I)) if not explicit_job else []
    years = _min_years(m) if re.search(r"year", m) else None
    if re.search(r"candidates?|applicants?|people|profiles?", m) and (skills or years is not None) and not explicit_job:
        args = {"limit": _top_n(m, 10)}
        if skills:
            args["skills"] = skills
        if years is not None:
            args["min_experience"] = years
        edu = next((lvl for lvl, rx in (("doctorate", r"phd|doctorate"), ("master", r"master|mca|msc"),
                                         ("bachelor", r"bachelor|bsc|bca"), ("diploma", r"diploma")) if re.search(rx, m)), None)
        if edu:
            args["education_level"] = edu
        return Plan([{"tool": "search_candidates", "args": args}], context_updates=upd)

    if re.search(r"candidates?|applicants?|top|best|rank|match", m) and job:
        return Plan([{"tool": "rank_candidates", "args": {"job_id": job.id, "limit": _top_n(m, 10)}}], context_updates=upd)
    if re.search(r"candidates?|applicants?|top|best|rank|match", m):
        return need_job()

    if cand and re.search(r"profile|details?|tell me about|show|who is", m):
        return Plan([{"tool": "get_candidate", "args": {"candidate_id": cand.id}}], context_updates=upd)

    return Plan(clarification="I couldn't map that to one of my approved actions. " + HELP_TEXT)
