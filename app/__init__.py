import logging
import os
from datetime import date, datetime

from flask import Flask, render_template, request, jsonify
from flask_wtf.csrf import CSRFError

from .config import Config, secret_key_problem
from .extensions import csrf, db, limiter, login_manager, migrate


def create_app(config_object=None):
    app = Flask(__name__, instance_path=str(Config.BASE_DIR_INSTANCE))
    app.config.from_object(config_object or Config)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if app.config.get("ENV_NAME") == "production" and not app.config.get("TESTING") and not app.config.get("SECRET_KEY_FROM_ENV"):
        raise RuntimeError("SECRET_KEY must be set when FLASK_ENV=production (sessions would break across workers).")
    if not app.config.get("TESTING") and not app.config.get("SECRET_KEY_FROM_ENV"):
        app.logger.warning("SECRET_KEY is not set; using a random per-run key (sessions reset on restart). "
                           "Set SECRET_KEY in .env.")
    if app.config.get("SECRET_KEY_FROM_ENV") and not app.config.get("TESTING"):
        problem = secret_key_problem(app.config["SECRET_KEY"])
        if problem:
            raise RuntimeError(f"Unsafe SECRET_KEY: {problem}. Generate a new one with: "
                               'python -c "import secrets; print(secrets.token_hex(32))"')
    os.makedirs(app.instance_path, exist_ok=True)  # the default SQLite database lives here
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    from . import models  # noqa: F401  (register models)
    from .auth.routes import bp as auth_bp
    from .dashboard.routes import bp as dashboard_bp
    from .candidates.routes import bp as candidates_bp
    from .resumes.routes import bp as resumes_bp
    from .jobs.routes import bp as jobs_bp
    from .matching.routes import bp as matching_bp
    from .agent.routes import bp as agent_bp
    from .admin.routes import bp as admin_bp
    for b in (auth_bp, dashboard_bp, candidates_bp, resumes_bp, jobs_bp, matching_bp, agent_bp, admin_bp):
        app.register_blueprint(b)

    register_filters(app)
    register_errors(app)
    register_cli(app)

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("Content-Security-Policy",
                                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                "script-src 'self'; font-src 'self'; frame-ancestors 'none'; form-action 'self'")
        if request.endpoint and request.endpoint != "static" and request.method == "GET":
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    return app


def register_filters(app):
    @app.template_filter("score_class")
    def score_class(v):
        v = v or 0
        return "high" if v >= 70 else "mid" if v >= 45 else "low"

    @app.template_filter("dt")
    def dt(v, fmt="%d %b %Y, %H:%M"):
        return v.strftime(fmt) if isinstance(v, (datetime, date)) else "-"

    @app.template_filter("ago")
    def ago(v):
        if not isinstance(v, datetime):
            return "-"
        s = (datetime.utcnow() - v).total_seconds()
        for n, u in ((86400, "d"), (3600, "h"), (60, "m")):
            if s >= n:
                return f"{int(s // n)}{u} ago"
        return "just now"

    @app.template_filter("edu_label")
    def edu_label(k):
        from .matching.engine import LEVEL_LABEL
        return LEVEL_LABEL.get(k, "Unknown")

    @app.template_filter("status_label")
    def status_label(s):
        return (s or "").replace("_", " ").title()

    @app.context_processor
    def inject():
        return {"app_name": "SmartHire AI", "today": date.today()}


def register_errors(app):
    def wants_json():
        return request.path.startswith("/agent/api") or request.is_json or request.headers.get("X-Requested-With") == "fetch"

    @app.errorhandler(403)
    def e403(e):
        if wants_json():
            return jsonify(error="You do not have permission to do that."), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def e404(e):
        if wants_json():
            return jsonify(error="Not found."), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def e413(e):
        if wants_json():
            return jsonify(error="Upload too large."), 413
        return render_template("errors/500.html", message="The upload was too large."), 413

    @app.errorhandler(CSRFError)
    def ecsrf(e):
        if wants_json():
            return jsonify(error="Security token expired. Reload the page."), 400
        return render_template("errors/500.html", message="Your security token expired. Please reload the page and try again."), 400

    @app.errorhandler(429)
    def e429(e):
        if wants_json():
            return jsonify(error="Too many requests. Please slow down."), 429
        return render_template("errors/500.html", message="Too many requests. Please wait a moment and try again."), 429

    @app.errorhandler(500)
    def e500(e):
        db.session.rollback()
        app.logger.exception("Unhandled server error")
        if wants_json():
            return jsonify(error="Internal server error."), 500
        return render_template("errors/500.html", message=None), 500


def register_cli(app):
    import click

    @app.cli.command("init-db")
    def init_db():
        """Create all tables directly (quick start). Prefer `flask db upgrade` for managed migrations."""
        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("create-admin")
    @click.option("--email", default=lambda: os.getenv("ADMIN_EMAIL"), help="Admin e-mail (or ADMIN_EMAIL)")
    @click.option("--name", default=lambda: os.getenv("ADMIN_NAME", "Administrator"))
    @click.option("--password", default=lambda: os.getenv("ADMIN_PASSWORD") or None,
                  help="Password (or ADMIN_PASSWORD). Prompted if omitted.")
    def create_admin(email, name, password):
        """Create (or promote) an administrator account."""
        from .models import User
        if not email:
            email = click.prompt("Admin e-mail")
        if not password:
            password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        from .auth.forms import password_problem
        problem = password_problem(password)
        if problem:
            raise click.ClickException(problem)
        u = User.query.filter_by(email=email.strip().lower()).first()
        if u:
            u.role, u.is_active_account = "admin", True
            u.set_password(password)
            click.echo(f"Existing user {u.email} promoted to administrator and password reset.")
        else:
            u = User(name=name, email=email, role="admin")
            u.set_password(password)
            db.session.add(u)
            click.echo(f"Administrator {u.email} created.")
        db.session.commit()

    @app.cli.command("seed-demo")
    @click.option("--reset", is_flag=True, help="Delete existing demo data first.")
    def seed_demo(reset):
        """Load fictional users, candidates, jobs and sample match results."""
        from .services.seed import seed
        click.echo(seed(reset=reset))

    @app.cli.command("download-models")
    def download_models():
        """Download/initialise the spaCy and Sentence-BERT models for offline use."""
        from .matching.embeddings import get_embedder
        try:
            emb = get_embedder({"EMBEDDING_BACKEND": "sbert", "SBERT_MODEL": app.config["SBERT_MODEL"]})
            click.echo(f"Sentence-BERT ready: {emb.name}")
        except Exception as exc:
            click.echo(f"Sentence-BERT could not be loaded: {exc}")
        try:
            import spacy
            try:
                spacy.load(app.config["SPACY_MODEL"])
            except OSError:
                from spacy.cli import download
                download(app.config["SPACY_MODEL"])
            click.echo(f"spaCy model ready: {app.config['SPACY_MODEL']}")
        except Exception as exc:
            click.echo(f"spaCy model could not be prepared: {exc}")
