import pytest

from app.extensions import db
from app.models import Candidate, Job
from app.services.sample_content import RESUMES
from app.utils.security import UploadError, safe_path
from tests.conftest import login, pdf_bytes
from tests.test_resumes import result, upload


def test_safe_path_blocks_traversal(app):
    for bad in ("../../etc/passwd", "..\\x.pdf", "/etc/passwd", "abc.pdf", "", None, "a" * 32 + ".exe"):
        with pytest.raises(UploadError):
            safe_path(bad)
    assert safe_path("0" * 32 + ".pdf").parent.name == "uploads"


def test_stored_files_not_served_statically(rc, app):
    r = result(upload(rc, "a.pdf", pdf_bytes(RESUMES["aarav_sharma"])))
    stored = db.session.get(Candidate, r["candidate_id"]).resume_stored_name
    assert rc.get(f"/uploads/{stored}").status_code == 404
    assert rc.get(f"/static/{stored}").status_code == 404


def test_download_requires_login_and_ownership(app, rc):
    r = result(upload(rc, "a.pdf", pdf_bytes(RESUMES["aarav_sharma"])))
    cid = r["candidate_id"]
    ok = rc.get(f"/candidates/{cid}/resume")
    assert ok.status_code == 200 and ok.data.startswith(b"%PDF")
    anon = app.test_client()
    assert anon.get(f"/candidates/{cid}/resume").status_code == 302
    from tests.conftest import make_user
    make_user("eve@example.com")
    eve = app.test_client(); login(eve, "eve@example.com")
    assert eve.get(f"/candidates/{cid}/resume").status_code == 404
    assert eve.get(f"/candidates/{cid}").status_code == 404
    assert eve.post(f"/candidates/{cid}/delete").status_code == 404
    assert db.session.get(Candidate, cid) is not None


def test_admin_can_access_any_candidate(app, rc, admin):
    cid = result(upload(rc, "a.pdf", pdf_bytes(RESUMES["aarav_sharma"])))["candidate_id"]
    ad = app.test_client(); login(ad, "admin@example.com")
    assert ad.get(f"/candidates/{cid}").status_code == 200


def test_jobs_are_private_to_owner(app, seeded):
    from tests.conftest import make_user
    make_user("eve@example.com")
    eve = app.test_client(); login(eve, "eve@example.com")
    jid = Job.query.first().id
    assert eve.get(f"/jobs/{jid}").status_code == 404
    assert eve.post(f"/jobs/{jid}/delete").status_code == 404
    assert b"Python Developer" not in eve.get("/jobs/").data


def test_output_is_escaped(rc):
    rc.post("/candidates/new", data={"full_name": "<script>alert(1)</script>", "review_status": "awaiting_review"})
    html = rc.get("/candidates/").data
    assert b"<script>alert(1)</script>" not in html and b"&lt;script&gt;" in html


def test_security_headers_and_no_stacktrace(rc):
    r = rc.get("/dashboard")
    assert r.headers["X-Frame-Options"] == "DENY" and "default-src 'self'" in r.headers["Content-Security-Policy"]
    r = rc.get("/does-not-exist")
    assert r.status_code == 404 and b"Traceback" not in r.data


def test_pages_have_no_inline_scripts(seeded, app):
    c = app.test_client(); login(c, "recruiter@smarthire.demo", "Demo12345")
    import re
    for url in ("/dashboard", "/candidates/", "/jobs/", "/agent/", "/matching/"):
        html = c.get(url).get_data(as_text=True)
        for m in re.finditer(r"<script(?![^>]*(?:src=|application/json))[^>]*>", html):
            pytest.fail(f"inline script on {url}: {m.group(0)}")
