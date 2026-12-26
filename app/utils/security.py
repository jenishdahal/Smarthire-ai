import hashlib
import os
import re
import secrets
import zipfile
from functools import wraps
from pathlib import Path

from flask import abort, current_app
from flask_login import current_user, login_required


def role_required(*roles):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapper(*a, **kw):
            if current_user.role not in roles:
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


admin_required = role_required("admin")


MAX_DOCX_UNZIPPED = 20 * 1024 * 1024
MAX_DOCX_XML = 2 * 1024 * 1024


class UploadError(Exception):
    pass


def validate_upload(file_storage):
    """Validate extension, declared MIME type, size and magic bytes. Returns (ext, data bytes)."""
    cfg = current_app.config
    name = file_storage.filename or ""
    if not name:
        raise UploadError("No file selected.")
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in cfg["ALLOWED_EXTENSIONS"]:
        raise UploadError(f"Unsupported file type '.{ext}'. Only PDF and DOCX are accepted.")
    mime = (file_storage.mimetype or "").lower()
    if mime and mime not in cfg["ALLOWED_MIME"][ext]:
        raise UploadError(f"File content type '{mime}' does not match a .{ext} document.")
    data = file_storage.read(cfg["MAX_UPLOAD_MB"] * 1024 * 1024 + 1)
    file_storage.seek(0)
    if len(data) > cfg["MAX_UPLOAD_MB"] * 1024 * 1024:
        raise UploadError(f"File is larger than the {cfg['MAX_UPLOAD_MB']} MB limit.")
    if not data:
        raise UploadError("The file is empty.")
    if ext == "pdf" and not data.startswith(b"%PDF"):
        raise UploadError("File is not a valid PDF (bad signature).")
    if ext == "docx":
        import io
        if not data.startswith(b"PK"):
            raise UploadError("File is not a valid DOCX (bad signature).")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" not in z.namelist():
                    raise UploadError("File is not a valid DOCX document.")
                if (sum(i.file_size for i in z.infolist()) > MAX_DOCX_UNZIPPED
                        or z.getinfo("word/document.xml").file_size > MAX_DOCX_XML):
                    raise UploadError("DOCX content is too large once unzipped to be a resume.")
        except zipfile.BadZipFile:
            raise UploadError("DOCX file is corrupted.")
    return ext, data


def upload_dir() -> Path:
    p = Path(current_app.config["UPLOAD_FOLDER"])
    p.mkdir(parents=True, exist_ok=True)
    return p


def store_file(data: bytes, ext: str) -> str:
    """Write bytes under a random, safe filename; returns the stored filename."""
    stored = f"{secrets.token_hex(16)}.{ext}"
    path = upload_dir() / stored
    with open(path, "wb") as fh:
        fh.write(data)
    return stored


def safe_path(stored_name: str) -> Path:
    """Resolve a stored filename inside the upload directory; refuse anything else (traversal)."""
    if not stored_name or not re.fullmatch(r"[0-9a-f]{32}\.(pdf|docx)", stored_name):
        raise UploadError("Invalid file reference.")
    base = upload_dir().resolve()
    p = (base / stored_name).resolve()
    if base not in p.parents:
        raise UploadError("Invalid file reference.")
    return p


def remove_file(stored_name):
    try:
        p = safe_path(stored_name)
        if p.exists():
            os.remove(p)
    except UploadError:
        pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
