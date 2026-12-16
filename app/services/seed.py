"""Seed fictional demo data. Resumes are parsed with the real parser; jobs are analysed with the real analyzer."""
from ..extensions import db
from ..matching import service as msvc
from ..models import (ActivityLog, AgentConversation, Candidate, Job, MatchResult, MatchRun, Skill, User)
from . import candidate_service
from .dictionary import edu_dict, skills_dict
from .job_analyzer import analyze_job
from .resume_parser import parse_resume
from .sample_content import JOBS, RESUMES

DEMO_PASSWORD = "Demo12345"  # development demo only
DEMO_USERS = [("Demo Admin", "admin@smarthire.demo", "admin"), ("Demo Recruiter", "recruiter@smarthire.demo", "recruiter")]


def seed(reset=False):
    if reset:
        for model in (MatchResult, MatchRun, AgentConversation, ActivityLog, Candidate, Job):
            model.query.delete()
        db.session.commit()
    users = {}
    for name, email, role in DEMO_USERS:
        u = User.query.filter_by(email=email).first()
        if not u:
            u = User(name=name, email=email, role=role)
            u.set_password(DEMO_PASSWORD)
            db.session.add(u)
        users[role] = u
    db.session.flush()
    owner = users["recruiter"]
    if Candidate.query.filter_by(owner_id=owner.id).count() or Job.query.filter_by(owner_id=owner.id).count():
        db.session.commit()
        return "Demo data already present (use --reset to rebuild)."
    sd, ed = skills_dict(), edu_dict()
    cands = []
    for key, text in RESUMES.items():
        parsed = parse_resume(text, sd, ed, None)
        c = Candidate(owner_id=owner.id, processing_status="parsed", resume_text=text)
        candidate_service.apply_parsed(c, parsed)
        db.session.add(c)
        cands.append(c)
    db.session.flush()
    jobs = []
    for spec in JOBS:
        a = analyze_job(spec["description"], sd, ed, spec["title"])
        j = Job(owner_id=owner.id, status="active", min_experience_years=a["min_experience_years"],
                required_education_level=a["education_level"], required_education_field=a["education_field"],
                required_certifications=a["certifications"], analysis=a,
                **{k: spec[k] for k in ("title", "department", "company", "description", "location", "employment_type", "vacancies")},
                salary_range=spec.get("salary_range"))
        db.session.add(j)
        db.session.flush()
        j.set_skills(a["required_skills"], a["preferred_skills"])
        jobs.append(j)
    db.session.commit()
    for j in jobs:
        msvc.match_job(j, cands, owner.id)
    db.session.add(ActivityLog(user_id=owner.id, action="seed_demo", details="Loaded fictional demo data"))
    db.session.commit()
    return (f"Seeded {len(cands)} candidates, {len(jobs)} jobs and {MatchResult.query.count()} match results. "
            f"Demo logins (development only): admin@smarthire.demo / recruiter@smarthire.demo, password {DEMO_PASSWORD}")
