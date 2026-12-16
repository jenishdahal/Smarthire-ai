from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.extensions import db
from app.models import ActivityLog, Candidate, Job, MatchResult, User
from app.services.job_analyzer import analyze_job
from app.services.dictionary import edu_dict, skills_dict
from tests.conftest import login

JOB_FORM = {"title": "Backend Engineer", "company": "Acme", "description": "Build services in Python with Flask and MySQL. " * 3,
            "required_skills": "py, flask, MySQL", "preferred_skills": "Docker", "min_experience_years": "3",
            "required_education_level": "bachelor", "vacancies": "2", "status": "active", "employment_type": "Full-time"}


def test_job_crud_and_status(rc):
    r = rc.post("/jobs/new", data=JOB_FORM)
    assert r.status_code == 302
    j = Job.query.one()
    assert j.required_skills == ["Flask", "MySQL", "Python"] and j.preferred_skills == ["Docker"] and j.status == "active"
    assert j.min_experience_years == 3 and j.owner.email == "rec@example.com" and j.analysis
    assert b"Backend Engineer" in rc.get(f"/jobs/{j.id}").data
    edit_page = rc.get(f"/jobs/{j.id}/edit").get_data(as_text=True)
    assert "Flask, MySQL, Python" in edit_page and "Docker" in edit_page
    rc.post(f"/jobs/{j.id}/edit", data={**JOB_FORM, "title": "Senior Backend Engineer", "required_skills": "Python"})
    j = db.session.get(Job, j.id)
    assert j.title == "Senior Backend Engineer" and j.required_skills == ["Python"]
    rc.post(f"/jobs/{j.id}/status", data={"status": "closed"})
    assert db.session.get(Job, j.id).status == "closed"
    assert rc.post(f"/jobs/{j.id}/status", data={"status": "bogus"}).status_code == 400
    rc.post(f"/jobs/{j.id}/delete")
    assert Job.query.count() == 0
    actions = {a.action for a in ActivityLog.query.all()}
    assert {"job_created", "job_edited", "job_status", "job_deleted"} <= actions


def test_job_validation(rc):
    r = rc.post("/jobs/new", data={**JOB_FORM, "title": "", "description": "short"})
    assert r.status_code == 200 and b"This field is required" in r.data and Job.query.count() == 0


def test_job_list_search_filter_pagination(seeded, app):
    c = app.test_client(); login(c, "recruiter@smarthire.demo", "Demo12345")
    assert b"Data Analyst" in c.get("/jobs/?q=analyst").data and b"Java Developer" not in c.get("/jobs/?q=analyst").data
    Job.query.filter_by(title="Java Developer").one().status = "paused"; db.session.commit()
    assert b"Java Developer" in c.get("/jobs/?status=paused").data and b"Data Analyst" not in c.get("/jobs/?status=paused").data
    for i in range(12):
        db.session.add(Job(owner_id=seeded.id, title=f"Extra {i}", description="d" * 30, status="draft"))
    db.session.commit()
    assert b"Next" in c.get("/jobs/").data and b"Extra" in c.get("/jobs/?page=2").data


def test_job_analysis_endpoint_and_rules(rc):
    r = rc.post("/jobs/analyze", json={"title": "Dev", "description": "Requirements:\n- Python and Flask\n- 5 years of experience\n- Master's degree in Computer Science\nPreferred:\n- Docker"})
    d = r.get_json()
    assert {"Python", "Flask"} == set(d["required_skills"]) and d["preferred_skills"] == ["Docker"]
    assert d["min_experience_years"] == 5 and d["education_level"] == "master" and d["education_field"] == "Computer Science"
    assert rc.post("/jobs/analyze", json={"description": "x"}).status_code == 400


def test_analyzer_does_not_invent_mandatory_requirements(app):
    a = analyze_job("We are a friendly company. Knowing some Python would be a plus. We use Docker internally.", skills_dict(), edu_dict())
    assert a["required_skills"] == [] and a["min_experience_years"] is None and a["education_level"] is None
    assert set(a["preferred_skills"]) == {"Python", "Docker"}


CAND_FORM = {"full_name": "Test Person", "email": "tp@example.com", "phone": "123", "location": "Kathmandu", "total_experience_years": "3.5",
             "highest_education": "master", "skills": "py, flask, Docker", "summary": "Hi", "review_status": "reviewed",
             "education_text": "MCA | Computer Science | Purbanchal University | 2022", "experience_text": "Developer | Acme | Jan 2020 | Dec 2022",
             "certifications": "AWS SAA\nGCP ACE", "languages": "English, Nepali"}


def test_candidate_crud(rc):
    assert rc.post("/candidates/new", data=CAND_FORM).status_code == 302
    c = Candidate.query.one()
    assert c.skill_names == ["Docker", "Flask", "Python"] and c.processing_status == "manual" and c.manually_verified
    assert c.education[0].level == "master" and c.experience[0].employer == "Acme" and len(c.certifications) == 2
    assert b"Test Person" in rc.get(f"/candidates/{c.id}").data
    page = rc.get(f"/candidates/{c.id}/edit").get_data(as_text=True)
    assert "Purbanchal University" in page and "AWS SAA" in page
    rc.post(f"/candidates/{c.id}/edit", data={**CAND_FORM, "full_name": "Renamed Person", "skills": "Python"})
    c = db.session.get(Candidate, c.id)
    assert c.full_name == "Renamed Person" and c.skill_names == ["Python"]
    rc.post(f"/candidates/{c.id}/review", data={"review_status": "shortlisted"})
    assert db.session.get(Candidate, c.id).review_status == "shortlisted"
    assert rc.post(f"/candidates/{c.id}/review", data={"review_status": "hired"}).status_code == 400
    rc.post(f"/candidates/{c.id}/delete")
    assert Candidate.query.count() == 0
    assert {"candidate_created", "candidate_edited", "candidate_review_status", "candidate_deleted"} <= {a.action for a in ActivityLog.query.all()}


def test_candidate_validation_and_duplicates(rc):
    assert b"Name is required" in rc.post("/candidates/new", data={**CAND_FORM, "full_name": ""}).data
    assert b"Invalid email" in rc.post("/candidates/new", data={**CAND_FORM, "email": "bad"}).data
    rc.post("/candidates/new", data=CAND_FORM)
    assert b"already exists" in rc.post("/candidates/new", data=CAND_FORM).data
    assert Candidate.query.count() == 1


def test_candidate_search_and_filters(seeded, app):
    c = app.test_client(); login(c, "recruiter@smarthire.demo", "Demo12345")
    get = lambda q: c.get("/candidates/?" + q).get_data(as_text=True)
    assert "Aarav Sharma" in get("q=aarav") and "Rohan Karki" not in get("q=aarav")
    assert "Priya Singh" in get("q=figma") and "Aarav Sharma" not in get("q=figma")
    assert "Aarav Sharma" in get("skills=Python,Flask") and "Rohan Karki" not in get("skills=Python,Flask")
    assert "Bikash Adhikari" in get("min_exp=8") and "Sneha Gurung" not in get("min_exp=8")
    assert "Aarav Sharma" in get("education=master") and "Rohan Karki" not in get("education=master")
    assert "Daniel Foster" in get("location=Austin") and "Aarav Sharma" not in get("location=Austin")
    assert "Aarav Sharma" in get("q=sharma&sort=name")


def test_candidate_deletion_cascades(seeded, app):
    c = Candidate.query.first(); cid = c.id
    assert MatchResult.query.filter_by(candidate_id=cid).count() == 6
    db.session.delete(c); db.session.commit()
    assert MatchResult.query.filter_by(candidate_id=cid).count() == 0


def test_db_constraints_and_error_handling(app, seeded):
    j = Job.query.first()
    db.session.add(MatchResult(candidate_id=Candidate.query.first().id, job_id=j.id, skill_score=1, semantic_score=1, experience_score=1, education_score=1, final_score=1))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
    db.session.add(User(name="x", email="recruiter@smarthire.demo", password_hash="h", role="recruiter"))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
    with pytest.raises(ValueError):
        User(name="x", email="y@z.co", password_hash="h", role="superuser")
    db.session.add(Job(title="bad", description="d", status="weird", vacancies=1))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
    assert Job.query.count() == 6  # session usable after failed commits


def test_500_page_is_safe_and_session_recovers(app, rc, monkeypatch):
    app.config["PROPAGATE_EXCEPTIONS"] = False
    app.config["TESTING"] = False
    from app.candidates import routes
    monkeypatch.setattr(routes, "visible_candidates", lambda *a, **k: (_ for _ in ()).throw(SQLAlchemyError("secret db password=hunter2")))
    r = rc.get("/candidates/")
    assert r.status_code == 500 and b"hunter2" not in r.data and b"Traceback" not in r.data and b"Something went wrong" in r.data
    app.config["TESTING"] = True


def test_every_page_renders(seeded, app):
    ad = seeded.__class__.query.filter_by(email="admin@smarthire.demo").one()
    c = app.test_client(); login(c, "admin@smarthire.demo", "Demo12345")
    cid = Candidate.query.first().id; j = Job.query.first(); rid = MatchResult.query.first().id
    urls = ["/dashboard", "/candidates/", f"/candidates/{cid}", f"/candidates/{cid}/edit", "/candidates/new", f"/candidates/{cid}/recommendations",
            "/resumes/upload", "/jobs/", "/jobs/new", f"/jobs/{j.id}", f"/jobs/{j.id}/edit", "/matching/", f"/matching/job/{j.id}",
            f"/matching/result/{rid}", "/agent/", "/admin/users", "/admin/users/new", f"/admin/users/{ad.id}/edit", "/admin/logs", "/admin/settings"]
    for u in urls:
        r = c.get(u)
        assert r.status_code == 200, (u, r.status_code)
        html = r.get_data(as_text=True)
        assert "SmartHire AI" in html and "Traceback" not in html
    for u in ("/login", "/register"):
        assert app.test_client().get(u).status_code == 200


def test_dashboard_numbers_come_from_database(seeded, app):
    from app.services.dashboard_service import build_dashboard
    d = build_dashboard(seeded)
    s = d["stats"]
    assert s["candidates"] == 8 and s["active_jobs"] == 6 and s["match_operations"] == 6
    assert s["avg_score"] == pytest.approx(sum(r.final_score for r in MatchResult.query.all()) / 48, abs=0.1)
    assert sum(d["chart"]["dist_values"]) == 48 and len(d["job_stats"]) == 6


def test_empty_dashboard_shows_zeroes_and_onboarding(rc):
    html = rc.get("/dashboard").get_data(as_text=True)
    assert "Let's get your first match running" in html and "0%" in html
