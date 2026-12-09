import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Load backend/.env first, then a project-root .env (existing values win).
load_dotenv(os.path.join(BASE_DIR, ".env"))
load_dotenv(os.path.join(BASE_DIR, "..", ".env"))

from flask import Flask, jsonify, render_template, request  # noqa: E402
from flask_cors import CORS  # noqa: E402
from flask_jwt_extended import JWTManager  # noqa: E402
from flask_migrate import Migrate  # noqa: E402
from sqlalchemy import inspect, text  # noqa: E402

from database.db import db  # noqa: E402
from routes.auth import auth_bp  # noqa: E402
from routes.profile import profile_bp  # noqa: E402
from routes.ai import ai_bp  # noqa: E402
from routes.progress_routes import progress_bp  # noqa: E402
from routes.dashboard import dashboard_bp  # noqa: E402
from routes.meal_plan import meal_plan_bp  # noqa: E402
from routes.ml_routes import ml_bp  # noqa: E402
from routes.accuracy import accuracy_bp  # noqa: E402

IS_PRODUCTION = bool(os.getenv("RENDER")) or os.getenv("FLASK_ENV") == "production"


def _database_url():
    url = os.getenv("DATABASE_URL", "sqlite:///peakpilot.db")
    # Hosts often hand out postgres://, which SQLAlchemy no longer accepts.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


def _secret(name, dev_default):
    value = os.getenv(name)
    if value:
        return value
    if IS_PRODUCTION:
        raise RuntimeError(f"{name} must be set in production.")
    return dev_default


LOCAL_ORIGIN_PATTERN = r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$"


def _allowed_origins():
    # Comma-separated list, e.g. "https://peakpilot.vercel.app,http://localhost:5173"
    raw = os.getenv("FRONTEND_URL", "http://localhost:5173,http://127.0.0.1:5173")
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]

    # During local development accept the frontend on any localhost port
    # (Vite moves to 5174+ if 5173 is busy; VS Code previews use other ports).
    if not IS_PRODUCTION:
        origins.append(LOCAL_ORIGIN_PATTERN)

    return origins


# =========================
# APP INITIALIZATION
# =========================
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "../frontend/templates"))

app.config["SECRET_KEY"] = _secret("SECRET_KEY", "dev-only-secret-key-not-for-production")
app.config["JWT_SECRET_KEY"] = _secret("JWT_SECRET_KEY", "dev-only-jwt-secret-key-not-for-production")
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(days=int(os.getenv("JWT_EXPIRES_DAYS", "7")))
app.config["SQLALCHEMY_DATABASE_URI"] = _database_url()
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
# Free Postgres (Neon) sleeps when idle; re-check connections before use.
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True, "pool_recycle": 280}

@app.after_request
def _warn_blocked_origin(response):
    """Log requests whose origin CORS refused, so the cause is easy to spot."""
    origin = request.headers.get("Origin")
    if origin and "Access-Control-Allow-Origin" not in response.headers:
        app.logger.warning(
            "CORS blocked origin %s. Add it to FRONTEND_URL to allow it.", origin
        )
    return response


CORS(
    app,
    resources={r"/*": {"origins": _allowed_origins()}},
    allow_headers=["Content-Type", "Authorization"],
)

db.init_app(app)
Migrate(app, db)
JWTManager(app)

# =========================
# BLUEPRINTS
# =========================
app.register_blueprint(auth_bp, url_prefix="/auth")
app.register_blueprint(profile_bp)
app.register_blueprint(ai_bp)
app.register_blueprint(progress_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(meal_plan_bp)
app.register_blueprint(ml_bp)
app.register_blueprint(accuracy_bp)


# =========================
# ROUTES
# =========================
@app.route("/")
def home():
    return {"application": "PeakPilot", "status": "running", "version": "1.1.0"}


@app.route("/health")
def health():
    return {"status": "ok"}


@app.route("/ui")
def ui():
    """Legacy static prototype (frontend/templates). The real UI is peakpilot-frontend."""
    return render_template("PeakPilot.html")


@app.errorhandler(404)
def not_found(_error):
    return jsonify({"error": "Not found"}), 404


@app.errorhandler(500)
def server_error(_error):
    db.session.rollback()
    return jsonify({"error": "Internal server error"}), 500


# =========================
# DATABASE SETUP
# =========================
def _add_missing_columns():
    """
    db.create_all() never alters existing tables. Add columns introduced
    after the first release so older databases keep working.
    """
    new_columns = {
        "users": {"equipment": "VARCHAR(50)"},
        "progress": {"diet_followed": "BOOLEAN"},
    }

    inspector = inspect(db.engine)
    for table, columns in new_columns.items():
        if not inspector.has_table(table):
            continue
        existing = {col["name"] for col in inspector.get_columns(table)}
        for name, sql_type in columns.items():
            if name not in existing:
                with db.engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))


with app.app_context():
    from models.user import User  # noqa: F401
    from models.plan import Plan  # noqa: F401
    from models.progress import Progress  # noqa: F401
    from models.meal_plan import MealPlan  # noqa: F401

    db.create_all()
    _add_missing_columns()


if __name__ == "__main__":
    app.run(debug=not IS_PRODUCTION)
