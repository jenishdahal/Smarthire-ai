"""Pure, testable hybrid matching algorithm (no Flask / database imports).

FINAL = 0.40*Skill + 0.30*Semantic + 0.20*Experience + 0.10*Education   (all components 0-100)

Documented policies
-------------------
Skill (deterministic)
    required_cov  = (matched_required + 0.5*related_required) / n_required
    preferred_cov = (matched_preferred + 0.5*related_preferred) / n_preferred
    score = 100*(0.80*required_cov + 0.20*preferred_cov)   if both lists exist
          = 100*required_cov                               if only required skills exist
          = 100*preferred_cov                              if only preferred skills exist
          = 50 (neutral, flagged "not specified")          if the job lists no skills
    "related" = a different skill from the same configured family (e.g. Flask ~ Django) gets half credit.
Semantic
    cosine of SBERT embeddings (job text vs candidate job-relevant text), clamped to [0,1] and linearly
    rescaled: score = 100 * clip((cos - 0.10) / (1.00 - 0.10), 0, 1). TF-IDF cosine is reported as
    supporting evidence only and is NOT part of the final score.
Experience
    no requirement -> 100 ; unknown -> not scored (see Unknown values) ;
    candidate >= required -> 100 ; otherwise 100 * candidate / required.
Education
    no requirement -> 100 ; unknown -> not scored (see Unknown values) ;
    level >= required -> 100 ; one level below -> 60 ; two below -> 30 ; else 0.
    If a required field is given and the candidate's fields don't include it, the score is capped at 70.
Unknown values
    A value the parser could not find is not penalised: the component takes the weighted mean of the
    other components (the same as leaving it out) and is flagged for a recruiter to check.
Ties
    Equal results are ordered by a seeded hash, not by upload order.
"""
import hashlib
from dataclasses import dataclass, field
from typing import List, Optional

WEIGHTS = {"skill": 0.40, "semantic": 0.30, "experience": 0.20, "education": 0.10}
COS_LOW, COS_HIGH = 0.10, 1.00
TIE_SEED = 2026
UNKNOWN_EXPERIENCE_SCORE = 40.0
UNKNOWN_EDUCATION_SCORE = 30.0
NO_SKILLS_LISTED_SCORE = 50.0
RELATED_CREDIT = 0.5
LEVEL_RANK = {"high_school": 1, "diploma": 2, "bachelor": 3, "master": 4, "phd": 5}
LEVEL_LABEL = {"high_school": "High School", "diploma": "Diploma", "bachelor": "Bachelor's",
               "master": "Master's", "phd": "PhD"}


@dataclass
class JobSpec:
    title: str = ""
    required_skills: List[str] = field(default_factory=list)
    preferred_skills: List[str] = field(default_factory=list)
    min_experience_years: Optional[float] = None
    education_level: Optional[str] = None
    education_field: Optional[str] = None
    certifications: List[str] = field(default_factory=list)


@dataclass
class CandidateSpec:
    skills: List[str] = field(default_factory=list)
    experience_years: Optional[float] = None
    education_level: Optional[str] = None
    education_fields: List[str] = field(default_factory=list)
    certifications: List[str] = field(default_factory=list)


def clamp(x, lo=0.0, hi=100.0):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return lo
    if x != x:  # NaN
        return lo
    return max(lo, min(hi, x))


def skill_score(job: JobSpec, cand: CandidateSpec, related_fn=None):
    """Returns (score, details). related_fn(skill, candidate_skill_list) -> list of related candidate skills."""
    have = {s.lower(): s for s in cand.skills}
    related_fn = related_fn or (lambda s, pool: [])

    def assess(skills):
        matched, related, missing = [], {}, []
        for s in skills:
            if s.lower() in have:
                matched.append(s)
            else:
                rel = related_fn(s, list(have.values()))
                if rel:
                    related[s] = rel
                else:
                    missing.append(s)
        n = len(skills)
        cov = (len(matched) + RELATED_CREDIT * len(related)) / n if n else None
        return matched, related, missing, cov

    rm, rr, rmiss, rcov = assess(job.required_skills)
    pm, pr, pmiss, pcov = assess(job.preferred_skills)
    if rcov is not None and pcov is not None:
        score = 100 * (0.8 * rcov + 0.2 * pcov)
    elif rcov is not None:
        score = 100 * rcov
    elif pcov is not None:
        score = 100 * pcov
    else:
        score = NO_SKILLS_LISTED_SCORE
    return clamp(score), {
        "matched_required": rm, "related_required": rr, "missing_required": rmiss,
        "matched_preferred": pm, "related_preferred": pr, "missing_preferred": pmiss,
        "required_total": len(job.required_skills), "preferred_total": len(job.preferred_skills),
        "not_specified": not job.required_skills and not job.preferred_skills,
    }


def semantic_score(cosine):
    """Map a cosine similarity to 0-100; invalid / negative values are handled safely."""
    try:
        c = float(cosine)
    except (TypeError, ValueError):
        return 0.0
    if c != c:
        return 0.0
    c = max(0.0, min(1.0, c))
    return clamp(100.0 * (c - COS_LOW) / (COS_HIGH - COS_LOW))


def experience_score(required, actual):
    """Returns (score, details)."""
    if not required:
        return 100.0, {"policy": "no minimum stated", "unknown": actual is None}
    if actual is None:
        return UNKNOWN_EXPERIENCE_SCORE, {"policy": "candidate experience unknown (conservative score)", "unknown": True}
    if actual >= required:
        return 100.0, {"policy": "meets or exceeds minimum", "unknown": False}
    return clamp(100.0 * actual / required), {"policy": "below minimum (proportional)", "unknown": False}


def education_score(req_level, req_field, cand_level, cand_fields):
    if not req_level:
        return 100.0, {"policy": "no education requirement stated", "unknown": cand_level is None}
    if not cand_level:
        return UNKNOWN_EDUCATION_SCORE, {"policy": "candidate education unknown (conservative score)", "unknown": True}
    diff = LEVEL_RANK.get(cand_level, 0) - LEVEL_RANK.get(req_level, 0)
    if diff >= 0:
        score, policy = 100.0, "meets or exceeds required level"
    elif diff == -1:
        score, policy = 60.0, "one level below requirement"
    elif diff == -2:
        score, policy = 30.0, "two levels below requirement"
    else:
        score, policy = 0.0, "far below requirement"
    field_note = None
    if req_field:
        if req_field not in (cand_fields or []):
            if score > 70:
                score = 70.0
            field_note = f"field of study '{req_field}' not found in candidate record (cap 70)"
        else:
            field_note = f"field of study '{req_field}' matches"
    return clamp(score), {"policy": policy, "field_note": field_note, "unknown": False}


def combine(skill, semantic, experience, education):
    """Final Score = 0.40*Skill + 0.30*Semantic + 0.20*Experience + 0.10*Education."""
    total = (WEIGHTS["skill"] * clamp(skill) + WEIGHTS["semantic"] * clamp(semantic)
             + WEIGHTS["experience"] * clamp(experience) + WEIGHTS["education"] * clamp(education))
    return round(clamp(total), 2)


def score_pair(job: JobSpec, cand: CandidateSpec, cosine: float, related_fn=None, tfidf=None):
    s, sd = skill_score(job, cand, related_fn)
    sem = semantic_score(cosine)
    ex, exd = experience_score(job.min_experience_years, cand.experience_years)
    ed, edd = education_score(job.education_level, job.education_field, cand.education_level, cand.education_fields)
    scores = {"skill": s, "semantic": sem, "experience": ex, "education": ed}
    unknown = [n for n, required, d in (("experience", job.min_experience_years, exd),
                                        ("education", job.education_level, edd)) if required and d["unknown"]]
    if unknown:
        known = {n: v for n, v in scores.items() if n not in unknown}
        neutral = sum(WEIGHTS[n] * v for n, v in known.items()) / sum(WEIGHTS[n] for n in known)
        ex = neutral if "experience" in unknown else ex
        ed = neutral if "education" in unknown else ed
        for d in (exd if "experience" in unknown else None, edd if "education" in unknown else None):
            if d:
                d["policy"] = "unknown, not scored (verify manually)"
    final = combine(s, sem, ex, ed)

    strengths, gaps = [], []
    if sd["matched_required"]:
        strengths.append(f"Matches {len(sd['matched_required'])} of {sd['required_total']} required skills: "
                         + ", ".join(sd["matched_required"]))
    if sd["matched_preferred"]:
        strengths.append("Has preferred skills: " + ", ".join(sd["matched_preferred"]))
    if sd["related_required"]:
        strengths.append("Related skills (partial credit): " + "; ".join(
            f"{k} ~ {', '.join(v)}" for k, v in sd["related_required"].items()))
    if job.min_experience_years and cand.experience_years is not None and cand.experience_years >= job.min_experience_years:
        strengths.append(f"{cand.experience_years:g} years of experience meets the {job.min_experience_years:g}-year minimum")
    if job.education_level and cand.education_level and ex is not None and edd["policy"].startswith("meets"):
        strengths.append(f"Education ({LEVEL_LABEL.get(cand.education_level)}) meets the requirement")
    if sem >= 60:
        strengths.append(f"Resume content is semantically close to the job description ({sem:.0f}/100)")

    if sd["missing_required"]:
        gaps.append("Missing required skills: " + ", ".join(sd["missing_required"]))
    if exd["unknown"] and job.min_experience_years:
        gaps.append("Years of experience could not be determined (verify manually)")
    elif job.min_experience_years and cand.experience_years is not None and cand.experience_years < job.min_experience_years:
        gaps.append(f"{cand.experience_years:g} years of experience is below the {job.min_experience_years:g}-year minimum")
    if edd["unknown"] and job.education_level:
        gaps.append("Education level could not be determined (verify manually)")
    elif job.education_level and edd["policy"] not in ("meets or exceeds required level",) and not edd["unknown"]:
        gaps.append(f"Education: {edd['policy']} (needs {LEVEL_LABEL.get(job.education_level)})")
    if edd.get("field_note") and "not found" in edd["field_note"]:
        gaps.append(edd["field_note"])
    if sem < 30:
        gaps.append(f"Low semantic similarity to the job description ({sem:.0f}/100)")
    missing_certs = [c for c in job.certifications if c.lower() not in {x.lower() for x in cand.certifications}]
    if missing_certs:
        gaps.append("Required certifications not found: " + ", ".join(missing_certs))

    explanation = (
        f"Final {final:.2f}% = 0.40×Skill {s:.1f} ({0.4*s:.1f}) + 0.30×Semantic {sem:.1f} ({0.3*sem:.1f}) "
        f"+ 0.20×Experience {ex:.1f} ({0.2*ex:.1f}) + 0.10×Education {ed:.1f} ({0.1*ed:.1f}). "
        f"Skills: {len(sd['matched_required'])}/{sd['required_total']} required matched"
        + (f", {len(sd['matched_preferred'])}/{sd['preferred_total']} preferred" if sd['preferred_total'] else "")
        + f". Experience: {exd['policy']}. Education: {edd['policy']}. "
        "This is a relative score, not a probability. It is a decision-support estimate based on job-related qualifications only; a human recruiter makes the final decision."
    )
    return {
        "skill_score": round(s, 2), "semantic_score": round(sem, 2), "experience_score": round(ex, 2),
        "education_score": round(ed, 2), "final_score": final,
        "matched_skills": sd["matched_required"] + sd["matched_preferred"],
        "missing_skills": sd["missing_required"],
        "related_skills": {**sd["related_required"], **sd["related_preferred"]},
        "strengths": strengths, "gaps": gaps, "explanation": explanation,
        "details": {"cosine": None if cosine is None else round(float(cosine), 4), "tfidf_cosine": tfidf,
                    "skill": sd, "experience": exd, "education": edd, "weights": WEIGHTS},
    }


def tie_key(identifier):
    return hashlib.sha256(f"{TIE_SEED}:{identifier}".encode()).hexdigest()


def rank(results):
    """Sort by descending final score, then skill score, then a seeded hash (repeatable, not upload order)."""
    return sorted(results, key=lambda r: (-r["final_score"], -r["skill_score"], tie_key(r.get("candidate_id", 0))))
