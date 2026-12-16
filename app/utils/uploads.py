"""Secure resume upload handling: validation, safe naming, controlled storage, authorised access."""
import hashlib
import os
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

from flask import current_app
from werkzeug.utils import secure_filename


class UploadError(Exception):
    pass


@dataclass
class SavedUpload:
    original_name: str
    stored_name: str
    path: str
    ext: str
    size: int
    sha256: str
    mime: str


def upload_dir() -> Path:
    p = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def safe_path(stored_name: str) -> Path:
    """Resolve a stored filename inside the upload dir; refuse anything that escapes it."""
    if not stored_name or os.path.basename(stored_name) != stored_name:
        raise UploadError("Invalid file reference.")
    base = upload_dir()
    full = (base / stored_name).resolve()
    if base not in full.parents:
        raise UploadError("Invalid file reference.")
    return full


def validate_and_save(file_storage) -> SavedUpload:
    cfg = current_app.config
    original = secure_filename(file_storage.filename or "") or "resume"
    if "." not in original:
        raise UploadError("File has no extension. Only PDF and DOCX are accepted.")
    ext = original.rsplit(".", 1)[1].lower()
    if ext not in cfg["ALLOWED_EXTENSIONS"]:
        raise UploadError(f"Unsupported file type '.{ext}'. Only PDF and DOCX are accepted.")
    mime = (file_storage.mimetype or "").lower()
    if mime and mime not in cfg["ALLOWED_MIME_TYPES"][ext]:
        raise UploadError(f"MIME type '{mime}' does not match a .{ext} file.")
    data = file_storage.read()
    max_bytes = cfg["MAX_UPLOAD_MB"] * 1024 * 1024
    if len(data) == 0:
        raise UploadError("The file is empty.")
    if len(data) > max_bytes:
        raise UploadError(f"File exceeds the {cfg['MAX_UPLOAD_MB']} MB limit.")
    # content sniffing: extension/MIME alone are not trusted
    if ext == "pdf" and not data[:5] == b"%PDF-":
        raise UploadError("File content is not a valid PDF.")
    if ext == "docx":
        if data[:4] != b"PK\x03\x04":
            raise UploadError("File content is not a valid DOCX.")
        import io

        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" not in z.namelist():
                    raise UploadError("File content is not a valid DOCX.")
        except zipfile.BadZipFile:
            raise UploadError("File content is not a valid DOCX (corrupted archive).")
    stored = f"{uuid.uuid4().hex}.{ext}"
    path = safe_path(stored)
    path.write_bytes(data)
    return SavedUpload(original, stored, str(path), ext, len(data), hashlib.sha256(data).hexdigest(), mime)


def delete_stored(stored_name: str | None) -> None:
    if not stored_name:
        return
    try:
        p = safe_path(stored_name)
        if p.exists():
            p.unlink()
    except (UploadError, OSError):
        pass
