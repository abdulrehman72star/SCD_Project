"""Flask web interface (second presentation layer over the same services)."""
import os
import secrets
from datetime import date
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)

from ..app import build_application
from ..exceptions import ClinicError
from ..models import Role


def create_app(db_path: str = "clinic.db", secret_key: str = None) -> Flask:
    """Application factory: builds the service layer and registers routes."""
    flask_app = Flask(__name__)
    flask_app.config["SECRET_KEY"] = (
        secret_key or os.environ.get("SECRET_KEY") or secrets.token_hex(32))
    flask_app.config["SESSION_COOKIE_HTTPONLY"] = True
    flask_app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    core = build_application(db_path)
    flask_app.extensions["clinic"] = core
    _register_routes(flask_app, core)
    return flask_app


def _register_routes(app: Flask, core) -> None:
    # ---------- helpers --------------------------------------------------
    @app.before_request
    def load_user():
        g.user = None
        if "username" in session:
            g.user = core.auth.get_user(session["username"])
            if g.user is None:
                session.clear()
        if request.method == "POST":
            token = session.get("csrf")
            if not token or token != request.form.get("csrf"):
                abort(400, "Invalid or missing CSRF token.")

    @app.context_processor
    def inject():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return {"csrf_token": session["csrf"], "user": g.get("user"),
                "today": date.today().isoformat()}

    def login_required(view):
        @wraps(view)
        def wrapper(*a, **kw):
            if g.user is None:
                return redirect(url_for("login"))
            return view(*a, **kw)
        return wrapper

    def admin_required(view):
        @wraps(view)
        @login_required
        def wrapper(*a, **kw):
            if g.user.role != Role.ADMIN:
                abort(403)
            return view(*a, **kw)
        return wrapper

    def attempt(action, success_message=None):
        """Run a service call; flash errors instead of crashing."""
        try:
            result = action()
            if success_message:
                flash(success_message, "success")
            return result
        except ClinicError as err:
            flash(str(err), "error")
        except ValueError:
            flash("Please enter valid numbers for IDs.", "error")
        return None

    def appointment_rows(appts):
        rows = []
        for a in appts:
            rows.append({"a": a,
                         "patient": core.patients.get(a.patient_id),
                         "doctor": core.doctors.get(a.doctor_id)})
        return rows

    # ---------- auth -----------------------------------------------------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            try:
                user = core.auth.authenticate(request.form.get("username"),
                                       request.form.get("password"))
                session.clear()
                session["username"] = user.username
                return redirect(url_for("dashboard"))
            except ClinicError as err:
                flash(str(err), "error")
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ---------- dashboard ------------------------------------------------
    @app.route("/")
    @login_required
    def dashboard():
        today = date.today().isoformat()
        todays = appointment_rows(core.appointments.list_by_date(today))
        return render_template("dashboard.html", rows=todays,
                               n_patients=len(core.patients.list_all()),
                               n_doctors=len(core.doctors.list_all()))

    # ---------- patients -------------------------------------------------
    @app.route("/patients", methods=["GET", "POST"])
    @login_required
    def patients():
        if request.method == "POST":
            f = request.form
            if attempt(lambda: core.patients.register(
                    f.get("name"), f.get("age"), f.get("gender"), f.get("phone")),
                    "Patient registered."):
                return redirect(url_for("patients"))
        q = request.args.get("q", "").strip()
        found = attempt(lambda: core.patients.search(q)) if q else None
        return render_template("patients.html",
                               patients=found if q and found is not None else core.patients.list_all(),
                               q=q)

    @app.route("/patients/<int:patient_id>")
    @login_required
    def patient_history(patient_id):
        patient = attempt(lambda: core.patients.get(patient_id))
        if patient is None:
            return redirect(url_for("patients"))
        rows = appointment_rows(core.appointments.history(patient_id))
        return render_template("history.html", patient=patient, rows=rows)

    # ---------- doctors --------------------------------------------------
    @app.route("/doctors", methods=["GET", "POST"])
    @login_required
    def doctors():
        if request.method == "POST":
            if g.user.role != Role.ADMIN:
                abort(403)
            f = request.form
            if attempt(lambda: core.doctors.add(
                    f.get("name"), f.get("specialization"), f.get("start"), f.get("end")),
                    "Doctor added."):
                return redirect(url_for("doctors"))
        return render_template("doctors.html", doctors=core.doctors.list_all())

    # ---------- appointments --------------------------------------------
    @app.route("/book", methods=["GET", "POST"])
    @login_required
    def book():
        f = request.values
        doctor_id, day = f.get("doctor_id", ""), f.get("date", "")
        if request.method == "POST" and f.get("time"):
            appt = attempt(lambda: core.appointments.book(
                int(f.get("patient_id", 0) or 0), int(doctor_id or 0), day,
                f.get("time"), f.get("reason", "")))
            if appt:
                flash(f"Appointment #{appt.id} booked for {appt.date} at {appt.time}.", "success")
                return redirect(url_for("appointments", date=appt.date))
        slots = []
        if doctor_id and day:
            slots = attempt(lambda: core.appointments.available_slots(int(doctor_id), day)) or []
        return render_template("book.html", patients=core.patients.list_all(),
                               doctors=core.doctors.list_all(), slots=slots,
                               sel_patient=f.get("patient_id", ""),
                               sel_doctor=doctor_id, sel_date=day,
                               reason=f.get("reason", ""))

    @app.route("/appointments")
    @login_required
    def appointments():
        day = request.args.get("date") or date.today().isoformat()
        appts = attempt(lambda: core.appointments.list_by_date(day)) or []
        return render_template("appointments.html", rows=appointment_rows(appts), day=day)

    @app.post("/appointments/<int:appt_id>/<action>")
    @login_required
    def appointment_action(appt_id, action):
        service = core.appointments
        day = request.form.get("date") or date.today().isoformat()
        if action == "cancel":
            attempt(lambda: service.cancel(appt_id), "Appointment cancelled.")
        elif action == "complete":
            attempt(lambda: service.complete(appt_id), "Appointment marked completed.")
        elif action == "reschedule":
            attempt(lambda: service.reschedule(appt_id, request.form.get("new_date"),
                                               request.form.get("new_time")),
                    "Appointment rescheduled.")
        else:
            abort(404)
        return redirect(url_for("appointments", date=day))

    # ---------- admin ----------------------------------------------------
    @app.route("/reports")
    @admin_required
    def reports():
        return render_template("reports.html", s=core.reports.summary(g.user))

    @app.route("/users", methods=["GET", "POST"])
    @admin_required
    def users():
        if request.method == "POST":
            f = request.form
            role = f.get("role")
            if role not in {r.value for r in Role}:
                flash("Invalid role.", "error")
            elif attempt(lambda: core.auth.register(f.get("username"), f.get("password"),
                                                    Role(role)), "User created."):
                return redirect(url_for("users"))
        return render_template("users.html")

    @app.errorhandler(403)
    def forbidden(_):
        return render_template("error.html", code=403,
                               message="Only administrators can do that."), 403

    @app.errorhandler(400)
    def bad_request(e):
        return render_template("error.html", code=400, message=e.description), 400

    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", code=404, message="Page not found."), 404
