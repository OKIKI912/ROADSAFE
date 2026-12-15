import os
import secrets
from hmac import compare_digest
from flask import Flask, session, request, abort
from app.database import Database

def create_app():
    app = Flask(__name__)

    production = (
        os.environ.get("RENDER", "").lower() == "true"
        or os.environ.get("FLASK_ENV", "").lower() == "production"
        or os.environ.get("APP_ENV", "").lower() == "production"
    )
    secret_key = os.environ.get("SECRET_KEY")
    if production and not secret_key:
        raise RuntimeError("SECRET_KEY must be configured in production.")

    app.config["SECRET_KEY"] = secret_key or "roadsafe-local-development-key"
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
    if production:
        app.config["SESSION_COOKIE_SECURE"] = True

    database = Database()
    database.initialize()
    app.extensions["roadsafe_db"] = database

    @app.context_processor
    def inject_csrf_token():
        def csrf_token():
            token = session.get("_csrf_token")
            if not token:
                token = secrets.token_urlsafe(32)
                session["_csrf_token"] = token
            return token
        return {"csrf_token": csrf_token}

    @app.before_request
    def protect_post_requests():
        if request.method == "POST" and not app.testing:
            expected = session.get("_csrf_token", "")
            supplied = request.form.get("csrf_token", "")
            if not expected or not supplied or not compare_digest(expected, supplied):
                abort(400, description="Invalid or missing security token. Refresh the page and try again.")

    from app.routes import main
    app.register_blueprint(main)

    return app
