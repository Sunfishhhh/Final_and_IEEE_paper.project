"""GridScope Flask application — GRD-04 Peak Shaving Discharge."""
from __future__ import annotations

import json
import os
import secrets
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import (
    Flask, abort, flash, redirect, render_template, request,
    send_from_directory, url_for,
)
from flask_login import (
    LoginManager, current_user, login_required, login_user, logout_user,
)
from flask_wtf.csrf import CSRFError, CSRFProtect
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from analysis.pipeline import DataValidationError, run_pipeline
from forms import ActionForm, LoginForm, ProfileForm, RegisterForm, StudentForm
from models import Profile, Student, User, db

STUDENT_NAME = "Suatin, John Paolo"
STUDENT_ID = "TUPM-26-1180"
TOPIC_ID = "GRD-04"
PROJECT_TITLE = "Battery Discharge and Residential Peak Demand: A Telemetry Analysis of Household H4"


def _get_secret(instance_path: Path) -> str:
    """Load a secret from the environment or create a persistent instance secret."""
    env_secret = os.environ.get("GRIDSCOPE_SECRET_KEY") or os.environ.get("LAB_SECRET_KEY")
    if env_secret:
        return env_secret
    secret_file = instance_path / ".secret_key"
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip()
    secret = secrets.token_hex(32)
    secret_file.write_text(secret, encoding="utf-8")
    return secret


def _read_json(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parent
    secret = (test_config or {}).get("SECRET_KEY") or _get_secret(Path(app.instance_path))
    app.config.update(
        SECRET_KEY=secret,
        SQLALCHEMY_DATABASE_URI="sqlite:///" + str(Path(app.instance_path) / "gridscope.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=False,  # Set True when deployed behind HTTPS.
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        UPLOAD_FOLDER=str(root / "static" / "uploads"),
        DATA_PATH=str(root / "data" / "H4_Wh.csv"),
        POWER_PATH=str(root / "data" / "H4_W.csv"),
        OUTPUT_DIR=str(root / "outputs"),
        ROLE_BASED=True,
        WTF_CSRF_TIME_LIMIT=3600,
    )
    if test_config:
        app.config.update(test_config)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    CSRFProtect(app)
    login_manager = LoginManager(app)
    login_manager.login_view = "login"
    login_manager.login_message = "Please sign in to access the protected research workspace."
    login_manager.login_message_category = "warning"

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    def can_manage_students():
        return not app.config["ROLE_BASED"] or current_user.role == "admin"

    def admin_required(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not can_manage_students():
                flash("Only administrators can manage student records.", "error")
                return redirect(url_for("students"))
            return view(*args, **kwargs)
        return wrapped

    @app.context_processor
    def common_context():
        return {
            "action_form": ActionForm(),
            "project_title": PROJECT_TITLE,
            "topic_id": TOPIC_ID,
            "student_name": STUDENT_NAME,
            "student_id": STUDENT_ID,
        }

    @app.route("/")
    def home():
        return render_template("home.html")

    @app.route("/about")
    def about():
        cleaning = _read_json(Path(app.config["OUTPUT_DIR"]) / "tables" / "cleaning_summary.json")
        return render_template("about.html", cleaning=cleaning)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        form = RegisterForm()
        if form.validate_on_submit():
            email = form.email.data.strip().lower()
            if User.query.filter_by(email=email).first():
                flash("An account with that email already exists.", "error")
                return redirect(url_for("register"))
            user = User(
                email=email,
                password=generate_password_hash(form.password.data),
                role="viewer",
            )
            user.profile = Profile(display_name=email.split("@")[0])
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("An account with that email already exists.", "error")
                return redirect(url_for("register"))
            flash("Account created successfully. You can now sign in.", "success")
            return redirect(url_for("login"))
        return render_template("register.html", form=form)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        form = LoginForm()
        if form.validate_on_submit():
            user = User.query.filter_by(email=form.email.data.strip().lower()).first()
            if user and check_password_hash(user.password, form.password.data):
                login_user(user)
                flash("Signed in successfully.", "success")
                next_page = request.args.get("next")
                # Only allow local relative redirects.
                if next_page and next_page.startswith("/") and not next_page.startswith("//"):
                    return redirect(next_page)
                return redirect(url_for("dashboard"))
            flash("Invalid email or password.", "error")
        return render_template("login.html", form=form)

    @app.post("/logout")
    @login_required
    def logout():
        form = ActionForm()
        if not form.validate_on_submit():
            abort(400)
        logout_user()
        return redirect(url_for("signed_out"))

    @app.route("/signed-out")
    def signed_out():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        return render_template("signed_out.html")

    @app.route("/dashboard")
    @login_required
    def dashboard():
        tables = Path(app.config["OUTPUT_DIR"]) / "tables"
        summary = _read_json(tables / "analysis_summary.json")
        if summary is None:
            flash("Research outputs are not available yet. Run the analysis pipeline.", "warning")
        return render_template("dashboard.html", summary=summary)

    @app.route("/dataset")
    @login_required
    def dataset():
        import pandas as pd
        tables = Path(app.config["OUTPUT_DIR"]) / "tables"
        cleaning = _read_json(tables / "cleaning_summary.json")
        validation = _read_json(tables / "power_validation.json")
        preview = []
        preview_path = tables / "cleaned_subset.csv"
        if preview_path.exists():
            preview = pd.read_csv(preview_path, nrows=12).to_dict(orient="records")
        groups = []
        groups_path = tables / "group_comparison.csv"
        if groups_path.exists():
            groups = pd.read_csv(groups_path).to_dict(orient="records")
        return render_template(
            "dataset.html", cleaning=cleaning, validation=validation,
            preview=preview, groups=groups,
        )

    @app.post("/run-analysis")
    @login_required
    def run_analysis():
        form = ActionForm()
        if not form.validate_on_submit():
            flash("The request expired. Refresh the page and try again.", "error")
            return redirect(url_for("dashboard"))
        try:
            run_pipeline(
                app.config["DATA_PATH"], app.config["POWER_PATH"], app.config["OUTPUT_DIR"]
            )
            flash("Analysis completed. Dashboard outputs have been refreshed.", "success")
        except (FileNotFoundError, DataValidationError, OSError, ValueError) as exc:
            app.logger.exception("Research analysis failed")
            flash(f"Analysis could not be completed: {exc}", "error")
        return redirect(url_for("dashboard"))

    @app.route("/research-output/<kind>/<path:filename>")
    @login_required
    def research_output(kind, filename):
        allowed = {
            "static": Path(app.config["OUTPUT_DIR"]) / "static",
            "animations": Path(app.config["OUTPUT_DIR"]) / "animations",
            "tables": Path(app.config["OUTPUT_DIR"]) / "tables",
        }
        if kind not in allowed:
            abort(404)
        return send_from_directory(allowed[kind], filename, as_attachment=False)

    # Activity 10 student-management route pattern retained as a legacy module.
    @app.route("/students")
    @login_required
    def students():
        records = Student.query.order_by(Student.full_name).all()
        return render_template(
            "students.html", students=records, form=StudentForm(),
            can_manage=can_manage_students(),
        )

    @app.post("/add-student")
    @admin_required
    def add_student():
        form = StudentForm()
        if form.validate_on_submit():
            record = Student(full_name=form.name.data.strip(), email=form.email.data.strip().lower())
            db.session.add(record)
            try:
                db.session.commit()
                flash("Student added successfully.", "success")
            except IntegrityError:
                db.session.rollback()
                flash("That student email already exists.", "error")
        else:
            flash("Please check the student details.", "error")
        return redirect(url_for("students"))

    @app.post("/delete-student/<int:record_id>")
    @admin_required
    def delete_student(record_id):
        if not ActionForm().validate_on_submit():
            abort(400)
        record = db.get_or_404(Student, record_id)
        db.session.delete(record)
        db.session.commit()
        flash("Student record deleted.", "success")
        return redirect(url_for("students"))

    # Activity 10 profile route retained, with validated image upload.
    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        profile_record = current_user.profile
        if profile_record is None:
            profile_record = Profile(
                user_id=current_user.id,
                display_name=current_user.email.split("@")[0],
            )
            db.session.add(profile_record)
            db.session.commit()
        form = ProfileForm(obj=profile_record)
        if form.validate_on_submit():
            picture = form.picture.data
            if picture and picture.filename:
                safe_name = secure_filename(picture.filename)
                extension = Path(safe_name).suffix.lower()
                formats = {
                    ".jpg": ("JPEG", "image/jpeg"),
                    ".jpeg": ("JPEG", "image/jpeg"),
                    ".png": ("PNG", "image/png"),
                }
                expected = formats.get(extension)
                try:
                    if not expected or picture.mimetype != expected[1]:
                        raise ValueError("Invalid image extension or MIME type.")
                    picture.stream.seek(0)
                    with Image.open(picture.stream) as image:
                        if image.format != expected[0]:
                            raise ValueError("Image contents do not match the extension.")
                        image.verify()
                    picture.stream.seek(0)
                    filename = f"{current_user.id}_{uuid4().hex}{extension}"
                    target = Path(app.config["UPLOAD_FOLDER"]) / filename
                    with Image.open(picture.stream) as image:
                        image.load()
                        image.thumbnail((800, 800))
                        image.convert("RGB" if expected[0] == "JPEG" else "RGBA").save(target, expected[0])
                    profile_record.image_filename = filename
                except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError):
                    flash("Please upload a valid JPG, JPEG, or PNG image.", "error")
                    return render_template("profile.html", form=form, user=profile_record), 400
            profile_record.display_name = form.display_name.data.strip()
            db.session.commit()
            flash("Profile updated successfully.", "success")
            return redirect(url_for("profile"))
        return render_template("profile.html", form=form, user=profile_record)

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        return render_template(
            "error.html", heading="Form or session expired",
            message="Refresh the page and submit the form again.",
        ), 400

    @app.errorhandler(404)
    def page_not_found(error):
        return render_template(
            "error.html", heading="404 — Page not found",
            message="The requested page does not exist.",
        ), 404

    @app.errorhandler(413)
    def file_too_large(error):
        return render_template(
            "error.html", heading="Upload too large",
            message="The selected file exceeds the 5 MB upload limit.",
        ), 413

    @app.after_request
    def protect_responses(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        if request.path.startswith(("/dashboard", "/dataset", "/research-output", "/profile", "/students")):
            response.headers["Cache-Control"] = "no-store"
        return response

    with app.app_context():
        db.create_all()
    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
