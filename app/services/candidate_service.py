import logging
import os

from flask import current_app

from ..extensions import db
from ..models import Candidate, Certification, Education, Experience, Language
from ..utils.security import (UploadError, remove_file, safe_path, sha256, store_file, validate_upload)
from .access import visible_candidates
from .dictionary import edu_dict, skills_dict
from .resume_parser import ExtractionError, extract_text, get_nlp, parse_resume

log = logging.getLogger(__name__)


def apply_parsed(c: Candidate, parsed: dict):
    c.full_name = parsed.get("full_name")
    c.email = parsed.get("email")
    c.phone = parsed.get("phone")
    c.location = parsed.get("location")
    c.summary = parsed.get("summary")
    c.total_experience_years = parsed.get("total_experience_years")
    c.highest_education = parsed.get("highest_education")
    c.sections = parsed.get("sections")
    conf = dict(parsed.get("confidence") or {})
    conf["_experience_source"] = parsed.get("experience_source")
    c.extraction_confidence = conf
    c.set_skills(parsed.get("skills", []))
    c.education.clear(); c.experience.clear(); c.certifications.clear(); c.languages.clear()
    db.session.flush()
    for e in parsed.get("education", []):
        c.education.append(Education(degree=e.get("degree"), level=e.get("level"), field=e.get("field"),
                                     institution=e.get("institution"), year=e.get("year")))
    for e in parsed.get("experience", []):
        yrs = round(e["months"] / 12, 1) if e.get("months") is not None else None
        c.experience.append(Experience(title=e.get("title"), employer=e.get("employer"), start_date=e.get("start"),
                                       end_date=e.get("end"), years=yrs, description=e.get("description")))
    for n in parsed.get("certifications", []):
        c.certifications.append(Certification(name=n[:250]))
    for n in parsed.get("languages", []):
        c.languages.append(Language(name=n))
    c.embedding = None
    c.embedding_hash = None


def parse_file_into(c: Candidate, path, ext):
    """Extract + parse; records status/error on the candidate instead of raising."""
    try:
        text = extract_text(str(path), ext)
    except ExtractionError as exc:
        c.processing_status = exc.status
        c.extraction_error = str(exc)
        return False
    except Exception as exc:  # parser bug / unexpected file problem
        log.exception("Unexpected extraction failure")
        c.processing_status = "failed"
        c.extraction_error = f"Unexpected error while reading the file: {type(exc).__name__}"
        return False
    c.resume_text = text
    try:
        parsed = parse_resume(text, skills_dict(), edu_dict(), get_nlp(current_app.config["SPACY_MODEL"]))
        apply_parsed(c, parsed)
        c.processing_status = "parsed"
        c.extraction_error = None
        c.review_status = "awaiting_review"
        c.manually_verified = False
    except Exception as exc:
        log.exception("Parsing failure")
        c.processing_status = "failed"
        c.extraction_error = f"Text was extracted but structuring failed: {type(exc).__name__}"
        return False
    return True


def ingest_resume(file_storage, owner):
    """Validate, store, parse and save one uploaded resume. Never raises for user-caused problems."""
    name = file_storage.filename or "resume"
    try:
        ext, data = validate_upload(file_storage)
    except UploadError as exc:
        return {"filename": name, "status": "rejected", "message": str(exc)}
    digest = sha256(data)
    dup = visible_candidates(owner).filter(Candidate.resume_hash == digest).first()
    if dup:
        return {"filename": name, "status": "duplicate", "message": "This exact file was already uploaded.",
                "candidate_id": dup.id}
    stored = store_file(data, ext)
    c = Candidate(owner_id=owner.id, resume_original_name=os.path.basename(name)[:255], resume_stored_name=stored,
                  resume_hash=digest, resume_mime=file_storage.mimetype)
    ok = parse_file_into(c, safe_path(stored), ext)
    if ok and c.email:
        same = visible_candidates(owner).filter(db.func.lower(Candidate.email) == c.email.lower()).first()
        if same:
            remove_file(stored)
            db.session.rollback()
            return {"filename": name, "status": "duplicate",
                    "message": f"A candidate with e-mail {c.email} already exists ({same.display_name}). "
                               "Use 'Replace resume' on that profile to update it.", "candidate_id": same.id}
    db.session.add(c)
    db.session.commit()
    status = {"parsed": "ok", "needs_ocr": "needs_ocr", "failed": "failed"}.get(c.processing_status, "failed")
    msg = {"ok": "Resume processed successfully.", "needs_ocr": c.extraction_error, "failed": c.extraction_error}[status]
    return {"filename": name, "status": status, "message": msg, "candidate_id": c.id, "name": c.full_name,
            "confidence": c.extraction_confidence, "skills": len(c.skill_names)}


def replace_resume(c: Candidate, file_storage):
    try:
        ext, data = validate_upload(file_storage)
    except UploadError as exc:
        return False, str(exc)
    digest = sha256(data)
    stored = store_file(data, ext)
    old = c.resume_stored_name
    c.resume_original_name = os.path.basename(file_storage.filename)[:255]
    c.resume_stored_name, c.resume_hash, c.resume_mime = stored, digest, file_storage.mimetype
    ok = parse_file_into(c, safe_path(stored), ext)
    db.session.commit()
    if old and old != stored:
        remove_file(old)
    return ok, (c.extraction_error if not ok else "Resume replaced and re-parsed.")


def delete_candidate(c: Candidate):
    stored = c.resume_stored_name
    db.session.delete(c)
    db.session.commit()
    if stored:
        remove_file(stored)
