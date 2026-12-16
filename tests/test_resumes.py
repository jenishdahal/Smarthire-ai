import io

import pytest

from app.extensions import db
from app.models import Candidate
from app.services.dictionary import edu_dict, skills_dict
from app.services.resume_parser import ExtractionError, extract_text, parse_resume
from app.services.sample_content import RESUMES
from tests.conftest import blank_pdf_bytes, docx_bytes, login, make_user, pdf_bytes


def upload(client, name, data, mime=None):
    return client.post("/resumes/upload", data={"resumes": (io.BytesIO(data), name, mime) if mime else (io.BytesIO(data), name)},
                       content_type="multipart/form-data", headers={"X-Requested-With": "fetch"})


def result(resp):
    return resp.get_json()["results"][0]


def test_parser_extracts_structured_fields(app):
    p = parse_resume(RESUMES["aarav_sharma"], skills_dict(), edu_dict())
    assert p["full_name"] == "Aarav Sharma" and p["email"] == "aarav.sharma@example.com"
    assert p["phone"].startswith("+977") and p["location"] == "Kathmandu, Nepal"
    assert {"Python", "Flask", "MySQL", "Docker"} <= set(p["skills"])
    assert p["highest_education"] == "master"
    assert [e["title"] for e in p["experience"]][0] == "Senior Python Developer"
    assert 6.5 <= p["total_experience_years"] <= 8.0
    assert "AWS Certified Developer - Associate" in p["certifications"]
    assert set(p["languages"]) == {"English", "Nepali", "Hindi"}


def test_parser_does_not_fabricate_missing_fields(app):
    p = parse_resume("Just some words about nothing in particular.\nNo structure at all here.", skills_dict(), edu_dict())
    assert p["email"] is None and p["phone"] is None and p["total_experience_years"] is None
    assert p["skills"] == [] and p["education"] == [] and p["highest_education"] is None


def test_overlapping_jobs_are_not_double_counted(app):
    text = "Jane Roe\njane@x.com\n\nExperience\nDev | A Co | Jan 2020 - Dec 2021\nDev | B Co | Jan 2021 - Dec 2022\n"
    p = parse_resume(text, skills_dict(), edu_dict())
    assert p["total_experience_years"] == pytest.approx(3.0, abs=0.15)  # 2020-01..2022-12 merged (35 months), not 4 years


def test_extract_pdf_and_docx(tmp_path):
    t = RESUMES["priya_singh"]
    (tmp_path / "a.pdf").write_bytes(pdf_bytes(t)); (tmp_path / "a.docx").write_bytes(docx_bytes(t))
    for ext in ("pdf", "docx"):
        text = extract_text(str(tmp_path / f"a.{ext}"), ext)
        assert "Priya Singh" in text and "Figma" in text


def test_scanned_pdf_reports_ocr_required(tmp_path):
    (tmp_path / "s.pdf").write_bytes(blank_pdf_bytes())
    with pytest.raises(ExtractionError) as e:
        extract_text(str(tmp_path / "s.pdf"), "pdf")
    assert e.value.status == "needs_ocr" and "OCR" in str(e.value)


def test_upload_pdf_and_docx_creates_candidates(rc):
    r1 = result(upload(rc, "a.pdf", pdf_bytes(RESUMES["aarav_sharma"]), "application/pdf"))
    r2 = result(upload(rc, "b.docx", docx_bytes(RESUMES["rohan_karki"]), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))
    assert r1["status"] == "ok" and r2["status"] == "ok"
    c = db.session.get(Candidate, r1["candidate_id"])
    assert c.full_name == "Aarav Sharma" and c.processing_status == "parsed" and "Flask" in c.skill_names
    assert c.resume_stored_name and c.resume_stored_name != "a.pdf"


def test_duplicate_file_and_duplicate_email(rc):
    data = pdf_bytes(RESUMES["aarav_sharma"])
    assert result(upload(rc, "a.pdf", data))["status"] == "ok"
    assert result(upload(rc, "again.pdf", data))["status"] == "duplicate"
    changed = pdf_bytes(RESUMES["aarav_sharma"] + "\nExtra line")
    r = result(upload(rc, "v2.pdf", changed))
    assert r["status"] == "duplicate" and "already exists" in r["message"]
    assert Candidate.query.count() == 1


@pytest.mark.parametrize("name,data,mime,msg", [
    ("x.exe", b"MZ....", None, "Unsupported"), ("x.pdf", b"not a pdf at all", None, "bad signature"),
    ("x.docx", b"PK\x03\x04junk", None, "corrupted"), ("x.pdf", b"", None, "empty"),
    ("x.pdf", b"%PDF-1.4 ...", "text/html", "does not match")])
def test_upload_rejections(rc, name, data, mime, msg):
    r = result(upload(rc, name, data, mime))
    assert r["status"] == "rejected" and msg in r["message"]
    assert Candidate.query.count() == 0


def test_upload_size_limit(rc, app):
    app.config["MAX_UPLOAD_MB"] = 1
    r = result(upload(rc, "big.pdf", b"%PDF" + b"0" * (1024 * 1024 + 10)))
    assert r["status"] == "rejected" and "larger" in r["message"]


def test_scanned_upload_flagged_not_pretended(rc):
    r = result(upload(rc, "scan.pdf", blank_pdf_bytes()))
    assert r["status"] == "needs_ocr"
    c = db.session.get(Candidate, r["candidate_id"])
    assert c.processing_status == "needs_ocr" and c.full_name is None and c.skill_names == []


def test_corrupted_pdf_handled(rc):
    r = result(upload(rc, "bad.pdf", b"%PDF-1.4 this is truncated garbage"))
    assert r["status"] == "failed" and Candidate.query.one().processing_status == "failed"


def test_upload_requires_login(client):
    assert client.post("/resumes/upload", data={}).status_code == 302
