import io
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import create_app  # noqa: E402
from app.config import TestingConfig  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import User  # noqa: E402
from app.services import seed as seed_mod  # noqa: E402
from app.services.sample_content import RESUMES  # noqa: E402


from flask.testing import FlaskClient  # noqa: E402


class CleanClient(FlaskClient):
    """The fixture keeps one app context open for the whole test, so Flask-Login's per-request cache on `g`
    would leak between clients. Clear it so every request authenticates from its own cookies."""

    def open(self, *a, **kw):
        from flask import g
        g.pop("_login_user", None)
        return super().open(*a, **kw)


@pytest.fixture()
def app(tmp_path):
    class Cfg(TestingConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")
    a = create_app(Cfg)
    a.test_client_class = CleanClient
    with a.app_context():
        db.create_all()
        yield a
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def make_user(email, role="recruiter", password="Passw0rd!x"):
    u = User(name=email.split("@")[0].title(), email=email, role=role)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    return u


def login(client, email, password="Passw0rd!x"):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=True)


@pytest.fixture()
def recruiter(app):
    return make_user("rec@example.com")


@pytest.fixture()
def other_recruiter(app):
    return make_user("other@example.com")


@pytest.fixture()
def admin(app):
    return make_user("admin@example.com", "admin")


@pytest.fixture()
def rc(client, recruiter):
    login(client, "rec@example.com")
    return client


@pytest.fixture()
def seeded(app):
    seed_mod.seed()
    return User.query.filter_by(email="recruiter@smarthire.demo").first()


def docx_bytes(text):
    import docx
    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def pdf_bytes(text):
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    y = 40
    for line in text.splitlines():
        page.insert_text((40, y), line, fontsize=9)
        y += 12
        if y > 800:
            page = doc.new_page(); y = 40
    data = doc.tobytes()
    doc.close()
    return data


def blank_pdf_bytes():
    import pymupdf
    doc = pymupdf.open()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data
