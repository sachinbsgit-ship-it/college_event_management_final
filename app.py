"""College Event Management System - Flask application."""
import os
import re
import secrets
import sqlite3
from datetime import date, datetime
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from database import BASE_DIR, CATEGORIES, STATUSES, get_connection, init_db

app = Flask(__name__)


def load_secret_key():
    """Read the key that signs login sessions, creating it on the first run."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(BASE_DIR, ".secret_key")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as file:
            file.write(secrets.token_hex(32))
    with open(path, encoding="utf-8") as file:
        return file.read().strip()


app.config["SECRET_KEY"] = load_secret_key()
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

init_db()  # create tables and sample data automatically

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

CATEGORY_ICONS = {
    "Technical Events": "bi-cpu",
    "Cultural Events": "bi-music-note-beamed",
    "Sports Events": "bi-trophy",
    "Workshops": "bi-tools",
    "Seminars": "bi-mic",
    "Hackathons": "bi-code-slash",
    "Club Activities": "bi-people",
}

# Every event together with the number of students registered for it.
EVENT_QUERY = """
    SELECT events.*, COUNT(registrations.id) AS registered
    FROM events
    LEFT JOIN registrations ON registrations.event_id = events.id
"""


# ---------------------------------------------------------------------------
# Database helpers (one connection per request)
# ---------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = get_connection()
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def get_event(event_id):
    """Return one event (with its registration count) or show a 404 page."""
    event = get_db().execute(
        EVENT_QUERY + " WHERE events.id = ? GROUP BY events.id", (event_id,)
    ).fetchone()
    if event is None:
        abort(404)
    return event


def registration_closed_reason(event):
    """Why a student cannot register right now, or None if they can."""
    if event["status"] != "Upcoming":
        return f"Registration is closed because this event is {event['status'].lower()}."
    if event["event_date"] < date.today().isoformat():
        return "Registration is closed because the event date has passed."
    if event["registered"] >= event["max_participants"]:
        return "This event is full."
    return None


def add_registration(user_id, event_id):
    """Register a student. Returns (success, message)."""
    db = get_db()
    try:
        # Lock the database so two people cannot take the last seat together.
        db.execute("BEGIN IMMEDIATE")
        event = get_event(event_id)
        already = db.execute(
            "SELECT 1 FROM registrations WHERE user_id = ? AND event_id = ?",
            (user_id, event_id),
        ).fetchone()
        if already:
            db.rollback()
            return False, f"Already registered for {event['event_name']}."
        reason = registration_closed_reason(event)
        if reason:
            db.rollback()
            return False, reason
        db.execute("INSERT INTO registrations (user_id, event_id) VALUES (?, ?)",
                   (user_id, event_id))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return False, "Registration failed. It may already exist."
    return True, f"Registration confirmed for {event['event_name']}."


# ---------------------------------------------------------------------------
# Login, roles and form protection
# ---------------------------------------------------------------------------
@app.before_request
def load_user_and_check_form():
    g.user = None
    if session.get("user_id"):
        g.user = get_db().execute(
            "SELECT id, name, email, role FROM users WHERE id = ?",
            (session["user_id"],),
        ).fetchone()
        if g.user is None:
            session.clear()

    # CSRF protection: every POST form must send back the token we gave it.
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
            abort(400, "Your form expired. Go back, refresh the page and try again.")


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


def login_required(role):
    """Allow a page only for a logged-in user with the given role."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please log in to continue.", "warning")
                next_page = request.path if request.method == "GET" else None
                return redirect(url_for("login", next=next_page))
            if g.user["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


admin_required = login_required("admin")
student_required = login_required("student")


def dashboard_url():
    if g.user and g.user["role"] == "admin":
        return url_for("admin_dashboard")
    return url_for("student_dashboard")


def safe_redirect_target(target):
    """Only follow links that stay inside this website."""
    if target and target.startswith("/") and not target.startswith("//") \
            and "\\" not in target and target.isprintable():
        return target
    return None


# ---------------------------------------------------------------------------
# Template helpers
# ---------------------------------------------------------------------------
@app.template_filter("nice_date")
def nice_date(value):
    return datetime.strptime(value[:10], "%Y-%m-%d").strftime("%d %b %Y")


@app.template_filter("nice_time")
def nice_time(value):
    return datetime.strptime(value, "%H:%M").strftime("%I:%M %p")


@app.context_processor
def shared_template_values():
    return {
        "csrf_token": csrf_token,
        "category_icons": CATEGORY_ICONS,
        "categories": CATEGORIES,
        "statuses": STATUSES,
        "dashboard_url": dashboard_url,
        "closed_reason": registration_closed_reason,
    }


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    db = get_db()
    featured = db.execute(
        EVENT_QUERY + """ WHERE events.status != 'Completed' AND events.event_date >= ?
            GROUP BY events.id ORDER BY events.event_date, events.event_time LIMIT 3""",
        (date.today().isoformat(),),
    ).fetchall()
    totals = db.execute(
        """SELECT (SELECT COUNT(*) FROM events) AS events,
                  (SELECT COUNT(*) FROM users WHERE role = 'student') AS students,
                  (SELECT COUNT(*) FROM registrations) AS registrations"""
    ).fetchone()
    return render_template("index.html", featured=featured, totals=totals)


@app.route("/events")
def events():
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "")

    conditions, values = [], []
    if search:
        # Treat % and _ typed by the user as normal characters.
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append("events.event_name LIKE ? ESCAPE '\\'")
        values.append(f"%{escaped}%")
    if category in CATEGORIES:
        conditions.append("events.category = ?")
        values.append(category)

    query = EVENT_QUERY
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    # Show upcoming events first, then ongoing, then completed.
    query += """ GROUP BY events.id
                 ORDER BY CASE events.status WHEN 'Upcoming' THEN 1
                          WHEN 'Ongoing' THEN 2 ELSE 3 END,
                          events.event_date, events.event_time"""
    event_list = get_db().execute(query, values).fetchall()
    return render_template("events.html", events=event_list, search=search,
                           selected_category=category)


@app.route("/events/<int:event_id>")
def event_details(event_id):
    event = get_event(event_id)
    is_registered = False
    if g.user and g.user["role"] == "student":
        is_registered = get_db().execute(
            "SELECT 1 FROM registrations WHERE user_id = ? AND event_id = ?",
            (g.user["id"], event_id),
        ).fetchone() is not None
    return render_template("event_details.html", event=event,
                           is_registered=is_registered)


# ---------------------------------------------------------------------------
# Registration, login and logout
# ---------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(dashboard_url())
    name = email = ""
    if request.method == "POST":
        name = " ".join(request.form.get("name", "").split())
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        errors = []
        if not 2 <= len(name) <= 60:
            errors.append("Name must be 2 to 60 characters long.")
        if len(email) > 120 or not EMAIL_PATTERN.match(email):
            errors.append("Enter a valid email address.")
        if not (8 <= len(password) <= 128 and re.search(r"[A-Za-z]", password)
                and re.search(r"\d", password)):
            errors.append("Password needs at least 8 characters with a letter and a number.")
        if password != confirm:
            errors.append("Passwords do not match.")

        if not errors:
            db = get_db()
            try:
                # The role is fixed here, so nobody can sign up as an admin.
                db.execute(
                    "INSERT INTO users (name, email, password, role) "
                    "VALUES (?, ?, ?, 'student')",
                    (name, email, generate_password_hash(password)),
                )
                db.commit()
                flash("Account created. You can log in now.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                errors.append("An account with this email already exists.")
        for error in errors:
            flash(error, "danger")
    return render_template("register.html", name=name, email=email)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(dashboard_url())
    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email = ?",
                                (email,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Welcome, {user['name']}!", "success")
            target = safe_redirect_target(request.args.get("next"))
            if target:
                return redirect(target)
            endpoint = "admin_dashboard" if user["role"] == "admin" else "student_dashboard"
            return redirect(url_for(endpoint))
        flash("Incorrect email or password.", "danger")
    return render_template("login.html", email=email)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Student pages
# ---------------------------------------------------------------------------
def my_registration_rows():
    return get_db().execute(
        """SELECT events.*, registrations.registration_date
           FROM registrations
           JOIN events ON events.id = registrations.event_id
           WHERE registrations.user_id = ?
           ORDER BY events.event_date, events.event_time""",
        (g.user["id"],),
    ).fetchall()


@app.route("/dashboard")
@student_required
def student_dashboard():
    mine = my_registration_rows()
    upcoming = get_db().execute(
        EVENT_QUERY + """ WHERE events.status = 'Upcoming' AND events.event_date >= ?
            GROUP BY events.id ORDER BY events.event_date, events.event_time""",
        (date.today().isoformat(),),
    ).fetchall()
    counts = {status: sum(1 for row in mine if row["status"] == status)
              for status in STATUSES}
    return render_template("student_dashboard.html", mine=mine, upcoming=upcoming,
                           counts=counts, registered_ids={row["id"] for row in mine})


@app.route("/my-registrations")
@student_required
def my_registrations():
    return render_template("my_registrations.html", registrations=my_registration_rows())


@app.route("/events/<int:event_id>/register", methods=["POST"])
@student_required
def register_for_event(event_id):
    success, message = add_registration(g.user["id"], event_id)
    flash(message, "success" if success else "warning")
    return redirect(url_for("event_details", event_id=event_id))


@app.route("/events/<int:event_id>/cancel", methods=["POST"])
@student_required
def cancel_registration(event_id):
    event = get_event(event_id)
    if event["status"] != "Upcoming":
        flash("You can cancel only while an event is upcoming.", "warning")
    else:
        db = get_db()
        deleted = db.execute(
            "DELETE FROM registrations WHERE user_id = ? AND event_id = ?",
            (g.user["id"], event_id),
        ).rowcount
        db.commit()
        if deleted:
            flash(f"Registration cancelled for {event['event_name']}.", "success")
        else:
            flash("You are not registered for this event.", "warning")
    return redirect(url_for("my_registrations"))


# ---------------------------------------------------------------------------
# Admin pages
# ---------------------------------------------------------------------------
def read_event_form(registered=0):
    """Collect and validate the add/edit event form. Returns (data, errors)."""
    fields = ["event_name", "description", "category", "event_date",
              "event_time", "venue", "max_participants", "status"]
    data = {field: request.form.get(field, "").strip() for field in fields}
    errors = []

    if not 3 <= len(data["event_name"]) <= 100:
        errors.append("Event name must be 3 to 100 characters long.")
    if not 10 <= len(data["description"]) <= 2000:
        errors.append("Description must be 10 to 2000 characters long.")
    if data["category"] not in CATEGORIES:
        errors.append("Choose a valid category.")
    if not 2 <= len(data["venue"]) <= 100:
        errors.append("Venue must be 2 to 100 characters long.")
    if data["status"] not in STATUSES:
        errors.append("Choose a valid status.")

    try:
        parsed = datetime.strptime(data["event_date"], "%Y-%m-%d").date()
        data["event_date"] = parsed.isoformat()
        if data["status"] == "Upcoming" and parsed < date.today():
            errors.append("An upcoming event cannot have a past date.")
    except ValueError:
        errors.append("Enter a valid date.")

    try:
        data["event_time"] = datetime.strptime(
            data["event_time"], "%H:%M").strftime("%H:%M")
    except ValueError:
        errors.append("Enter a valid time.")

    try:
        seats = int(data["max_participants"])
        if not 1 <= seats <= 10000:
            errors.append("Maximum participants must be between 1 and 10000.")
        elif seats < registered:
            errors.append(f"{registered} students are already registered, "
                          "so the limit cannot be lower than that.")
        data["max_participants"] = seats
    except ValueError:
        errors.append("Maximum participants must be a whole number.")

    return data, errors


@app.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    event_list = db.execute(
        EVENT_QUERY + " GROUP BY events.id ORDER BY events.event_date DESC"
    ).fetchall()
    stats = {
        "events": len(event_list),
        "students": db.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'student'").fetchone()[0],
        "registrations": sum(event["registered"] for event in event_list),
    }
    for status in STATUSES:
        stats[status] = sum(1 for event in event_list if event["status"] == status)
    category_counts = {
        category: sum(1 for event in event_list if event["category"] == category)
        for category in CATEGORIES
    }
    return render_template("admin_dashboard.html", events=event_list, stats=stats,
                           category_counts=category_counts)


@app.route("/admin/events/add", methods=["GET", "POST"])
@admin_required
def add_event():
    event = {"status": "Upcoming"}
    if request.method == "POST":
        event, errors = read_event_form()
        if not errors:
            db = get_db()
            db.execute(
                """INSERT INTO events (event_name, description, category, event_date,
                       event_time, venue, max_participants, status)
                   VALUES (:event_name, :description, :category, :event_date,
                       :event_time, :venue, :max_participants, :status)""",
                event,
            )
            db.commit()
            flash("Event created.", "success")
            return redirect(url_for("admin_dashboard"))
        for error in errors:
            flash(error, "danger")
    return render_template("add_event.html", event=event)


@app.route("/admin/events/<int:event_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_event(event_id):
    current = get_event(event_id)
    event = current
    if request.method == "POST":
        event, errors = read_event_form(registered=current["registered"])
        if not errors:
            db = get_db()
            db.execute(
                """UPDATE events SET event_name = :event_name,
                       description = :description, category = :category,
                       event_date = :event_date, event_time = :event_time,
                       venue = :venue, max_participants = :max_participants,
                       status = :status
                   WHERE id = :id""",
                {**event, "id": event_id},
            )
            db.commit()
            flash("Event updated.", "success")
            return redirect(url_for("admin_dashboard"))
        for error in errors:
            flash(error, "danger")
    return render_template("edit_event.html", event=event, event_id=event_id)


@app.route("/admin/events/<int:event_id>/status", methods=["POST"])
@admin_required
def update_status(event_id):
    event = get_event(event_id)
    status = request.form.get("status", "")
    if status not in STATUSES:
        flash("Choose a valid status.", "danger")
    elif status == "Upcoming" and event["event_date"] < date.today().isoformat():
        flash("This date has passed. Edit the date before marking it upcoming.", "warning")
    else:
        db = get_db()
        db.execute("UPDATE events SET status = ? WHERE id = ?", (status, event_id))
        db.commit()
        flash(f"{event['event_name']} is now {status}.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/events/<int:event_id>/delete", methods=["POST"])
@admin_required
def delete_event(event_id):
    event = get_event(event_id)
    db = get_db()
    db.execute("DELETE FROM events WHERE id = ?", (event_id,))
    db.commit()  # its registrations are removed by ON DELETE CASCADE
    flash(f"{event['event_name']} was deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/registrations")
@admin_required
def manage_registrations():
    db = get_db()
    selected = request.args.get("event_id", type=int)
    all_events = db.execute(
        EVENT_QUERY + " GROUP BY events.id ORDER BY events.event_date"
    ).fetchall()
    if selected is not None:
        shown = [get_event(selected)]
    else:
        shown = all_events

    rows = db.execute(
        """SELECT registrations.id, registrations.event_id,
                  registrations.registration_date, users.name, users.email
           FROM registrations
           JOIN users ON users.id = registrations.user_id
           ORDER BY users.name"""
    ).fetchall()
    by_event = {}
    for row in rows:
        by_event.setdefault(row["event_id"], []).append(row)

    students = db.execute(
        """SELECT users.id, users.name, users.email,
                  COUNT(registrations.id) AS total
           FROM users
           LEFT JOIN registrations ON registrations.user_id = users.id
           WHERE users.role = 'student'
           GROUP BY users.id ORDER BY users.name"""
    ).fetchall()
    return render_template("manage_registrations.html", all_events=all_events,
                           shown=shown, by_event=by_event, students=students,
                           selected=selected)


@app.route("/admin/registrations/add", methods=["POST"])
@admin_required
def admin_add_registration():
    event_id = request.form.get("event_id", type=int)
    user_id = request.form.get("user_id", type=int)
    student = get_db().execute(
        "SELECT id FROM users WHERE id = ? AND role = 'student'", (user_id,)
    ).fetchone()
    if event_id is None or student is None:
        flash("Choose both a student and an event.", "danger")
        return redirect(url_for("manage_registrations"))
    success, message = add_registration(user_id, event_id)
    flash(message, "success" if success else "warning")
    return redirect(url_for("manage_registrations", event_id=event_id))


@app.route("/admin/registrations/<int:registration_id>/delete", methods=["POST"])
@admin_required
def admin_remove_registration(registration_id):
    db = get_db()
    row = db.execute("SELECT event_id FROM registrations WHERE id = ?",
                     (registration_id,)).fetchone()
    if row is None:
        abort(404)
    db.execute("DELETE FROM registrations WHERE id = ?", (registration_id,))
    db.commit()
    flash("Registration removed.", "success")
    return redirect(url_for("manage_registrations", event_id=row["event_id"]))


# ---------------------------------------------------------------------------
# Error pages
# ---------------------------------------------------------------------------
@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(500)
def show_error(error):
    code = getattr(error, "code", 500)
    messages = {
        403: "You do not have permission to open this page.",
        404: "The page or event you asked for does not exist.",
        405: "That action is not allowed this way. Please use the buttons on the site.",
        500: "Something went wrong on our side. Please try again.",
    }
    message = messages.get(code) or getattr(error, "description", "Bad request.")
    # A failed form check can happen before the user was loaded.
    if "user" not in g:
        g.user = None
    return render_template("error.html", code=code, message=message), code


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
