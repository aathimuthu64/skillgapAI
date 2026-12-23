import os
from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFError
from sqlalchemy import text
from werkzeug.middleware.proxy_fix import ProxyFix
from config import Config
from app.extensions import csrf, db, login_manager, migrate


def create_app(config_class=Config):
    """Application factory creating and configuring the Flask app."""
    app = Flask(__name__)
    app.config.from_object(config_class)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["REPORT_FOLDER"], exist_ok=True)
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Import models so SQLAlchemy and Flask-Migrate register all metadata
    from app import models  # noqa: F401

    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.user import user_bp
    from app.routes.resume import resume_bp
    from app.routes.jobs import jobs_bp
    from app.routes.admin import admin_bp
    from app.routes.api import api_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(resume_bp)
    app.register_blueprint(jobs_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)

    from app.services.gov_scheduler import start_government_scheduler
    start_government_scheduler(app)

    @app.route("/health")
    def health_check():
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify({"status": "ok", "database": db.engine.dialect.name}), 200
        except Exception as exc:
            return jsonify({"status": "error", "detail": str(exc)}), 500

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        flash("Session expired or invalid form token. Please try submitting again.", "warning")
        target = request.referrer
        if target and (target.startswith("/") or request.host_url in target):
            return redirect(target)
        return redirect(url_for("auth.login"))

    @app.errorhandler(413)
    def request_entity_too_large(error):
        flash("Uploaded file is too large. Maximum allowed size is 5 MB.", "danger")
        return redirect(url_for("resume.upload"))

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    return app
