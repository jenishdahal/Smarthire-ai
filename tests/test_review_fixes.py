"""Regression tests for the problems found in Review 1."""
import io
import time
import zipfile

import pytest
from werkzeug.datastructures import FileStorage

from app import create_app
from app.config import TestingConfig, secret_key_problem
from app.extensions import db
from app.models import Candidate, Education, Experience, Job, MatchResult
from app.services.cleaning import normalize_text, remove_contact_details
from app.services.dictionary import edu_dict, skills_dict
from app.services.resume_parser import parse_resume
from app.utils.security import UploadError, validate_upload
from conftest import docx_bytes, login


def test_unsafe_secret_keys_are_rejected():
    assert secret_key_problem("change-me")
    assert secret_key_problem("a" * 10)
    assert secret_key_problem("f" * 64) is None

    class Cfg(TestingConfig):
        TESTING = False
        SECRET_KEY = "change-me"
        SECRET_KEY_FROM_ENV = True

    with pytest.raises(RuntimeError):
        create_app(Cfg)


def test_job_page_hides_other_recruiters_candidates(client, recruiter, other_recruiter):
    job = Job(owner_id=recruiter.id, title="Developer", description="Python developer", status="active")
    theirs = Candidate(owner_id=other_recruiter.id, full_name="Hidden Person", processing_status="manual")
    db.session.add_all([job, theirs])
    db.session.flush()
    db.session.add(MatchResult(candidate_id=theirs.id, job_id=job.id, skill_score=50, semantic_score=50,
                               experience_score=50, education_score=50, final_score=50))
    db.session.commit()
    login(client, recruiter.email)
    for url in (f"/jobs/{job.id}", f"/matching/job/{job.id}", "/matching/", "/jobs/", "/dashboard"):
        response = client.get(url)
        assert response.status_code == 200
        assert b"Hidden Person" not in response.data
    assert b"Matching results (0)" in client.get(f"/jobs/{job.id}").data


def test_saving_an_unchanged_profile_keeps_experience_text(rc, recruiter):
    c = Candidate(owner_id=recruiter.id, full_name="Test Person", processing_status="parsed",
                  review_status="awaiting_review")
    c.experience.append(Experience(title="Developer", employer="Acme", start_date="Jan 2020",
                                   end_date="Present", years=3.0, description="Built the billing API"))
    c.education.append(Education(field="Computer Science", institution="Example University", level="bachelor"))
    db.session.add(c)
    db.session.commit()
    response = rc.post(f"/candidates/{c.id}/edit", data={
        "full_name": "Test Person", "review_status": "awaiting_review",
        "experience_text": "Developer | Acme | Jan 2020 | Present",
        "education_text": " | Computer Science | Example University | "}, follow_redirects=True)
    assert response.status_code == 200
    saved = db.session.get(Candidate, c.id)
    assert saved.experience[0].description == "Built the billing API"
    assert saved.experience[0].years == 3.0
    assert saved.education[0].level == "bachelor"


def test_oversized_docx_is_rejected(app):
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", "a" * (3 * 1024 * 1024))
    bomb.seek(0)
    with app.test_request_context(), pytest.raises(UploadError):
        validate_upload(FileStorage(bomb, filename="big.docx"))
    assert validate_upload(FileStorage(io.BytesIO(docx_bytes("A normal resume")), filename="ok.docx"))


def test_very_long_line_parses_quickly(app):
    started = time.perf_counter()
    parse_resume(normalize_text("a." * 500_000), skills_dict(), edu_dict())
    assert time.perf_counter() - started < 15


def test_cleaning():
    assert normalize_text("Ｐｙｔｈｏｎ   developer\r\n\r\n\r\n\x00SQL") == "Python developer\n\nSQL"
    cleaned = remove_contact_details("a@b.com +977 9800000001 www.x.com/me Jan 2019 - 2021")
    assert "a@b.com" not in cleaned and "9800000001" not in cleaned and "Jan 2019 - 2021" in cleaned


def test_years_with_apostrophe_are_read(app):
    parsed = parse_resume("Jane Doe\n4 years’ experience in Java", skills_dict(), edu_dict())
    assert parsed["total_experience_years"] == 4.0
