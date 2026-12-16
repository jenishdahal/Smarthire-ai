"""Builds the job-related text used for semantic matching. Names, contact details and
location are deliberately excluded so protected/irrelevant attributes never influence scores."""
import hashlib


def candidate_semantic_text(c) -> str:
    parts = []
    if c.skill_names:
        parts.append("Skills: " + ", ".join(c.skill_names))
    if c.summary:
        parts.append(c.summary)
    for e in c.experience:
        line = " ".join(x for x in [e.title, e.employer and f"at {e.employer}", e.description] if x)
        if line:
            parts.append(line)
    sec = c.sections or {}
    if not c.experience and sec.get("experience"):
        parts.append(sec["experience"])
    for ed in c.education:
        line = " ".join(x for x in [ed.degree, ed.field] if x)
        if line:
            parts.append(line)
    if c.certifications:
        parts.append("Certifications: " + ", ".join(x.name for x in c.certifications))
    if sec.get("projects"):
        parts.append(sec["projects"])
    return "\n".join(parts)[:6000]


def job_semantic_text(j) -> str:
    parts = [j.title or "", j.description or ""]
    if j.required_skills:
        parts.append("Required skills: " + ", ".join(j.required_skills))
    if j.preferred_skills:
        parts.append("Preferred skills: " + ", ".join(j.preferred_skills))
    return "\n".join(p for p in parts if p)[:6000]


def text_hash(text: str, model: str = "") -> str:
    return hashlib.sha256((model + "\x00" + (text or "")).encode("utf-8")).hexdigest()
