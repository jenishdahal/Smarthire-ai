from app.extensions import db
from app.models import User
from tests.conftest import login, make_user


def test_protected_pages_redirect_to_login(client):
    for url in ("/dashboard", "/candidates/", "/jobs/", "/matching/", "/agent/", "/admin/users"):
        r = client.get(url)
        assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_password_is_hashed(app, recruiter):
    assert recruiter.password_hash != "Passw0rd!x" and "Passw0rd" not in recruiter.password_hash
    assert recruiter.check_password("Passw0rd!x") and not recruiter.check_password("wrong")


def test_login_logout_flow(client, recruiter):
    assert b"Invalid email or password" in login(client, "rec@example.com", "nope").data
    r = login(client, "rec@example.com")
    assert b"Dashboard" in r.data
    assert client.post("/logout", follow_redirects=True).status_code == 200
    assert client.get("/dashboard").status_code == 302


def test_open_redirect_blocked(client, recruiter):
    r = client.post("/login?next=https://evil.example/x", data={"email": "rec@example.com", "password": "Passw0rd!x"})
    assert r.headers["Location"].endswith("/dashboard")


def test_registration_creates_recruiter_only(client):
    r = client.post("/register", data={"name": "New Person", "email": "New@Example.com", "password": "abcdef12", "confirm": "abcdef12"})
    assert r.status_code == 302
    u = User.query.filter_by(email="new@example.com").first()
    assert u and u.role == "recruiter"


def test_registration_rejects_weak_password_and_duplicates(client, recruiter):
    r = client.post("/register", data={"name": "X Y", "email": "x@example.com", "password": "short", "confirm": "short"})
    assert b"at least 8 characters" in r.data
    r = client.post("/register", data={"name": "X Y", "email": "rec@example.com", "password": "abcdef12", "confirm": "abcdef12"})
    assert b"already exists" in r.data


def test_recruiter_cannot_access_admin(rc):
    for url in ("/admin/users", "/admin/logs", "/admin/settings", "/admin/users/new"):
        assert rc.get(url).status_code == 403


def test_admin_can_manage_users(client, admin):
    login(client, "admin@example.com")
    assert client.get("/admin/users").status_code == 200
    r = client.post("/admin/users/new", data={"name": "Made User", "email": "made@example.com", "role": "recruiter", "password": "abcdef12"})
    assert r.status_code == 302
    u = User.query.filter_by(email="made@example.com").first()
    assert u
    client.post(f"/admin/users/{u.id}/toggle")
    assert db.session.get(User, u.id).is_active_account is False
    assert b"deactivated" in login(client.application.test_client(), "made@example.com", "abcdef12").data


def test_deactivated_user_cannot_login(client, app):
    u = make_user("gone@example.com")
    u.is_active_account = False
    db.session.commit()
    assert b"deactivated" in login(client, "gone@example.com").data
    assert client.get("/dashboard").status_code == 302


def test_admin_cannot_demote_self(client, admin):
    login(client, "admin@example.com")
    r = client.post(f"/admin/users/{admin.id}/edit", data={"name": "Admin", "email": "admin@example.com", "role": "recruiter"})
    assert b"cannot remove your own" in r.data


def test_csrf_enforced_when_enabled(app):
    app.config["WTF_CSRF_ENABLED"] = True
    c = app.test_client()
    assert c.post("/login", data={"email": "a@b.co", "password": "x"}).status_code == 400
