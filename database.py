"""Database layer: connection, table creation and sample data (SQLite)."""
import os
import sqlite3
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "college_events.db")

CATEGORIES = [
    "Technical Events",
    "Cultural Events",
    "Sports Events",
    "Workshops",
    "Seminars",
    "Hackathons",
    "Club Activities",
]
STATUSES = ["Upcoming", "Ongoing", "Completed"]

# Demo accounts created on first run (for testing only).
ADMIN_EMAIL = "admin@college.edu"
ADMIN_PASSWORD = "Admin@123"
STUDENT_EMAIL = "student@college.edu"
STUDENT_PASSWORD = "Student@123"


def _quoted(values):
    """Turn a list of fixed constants into 'a', 'b', 'c' for a CHECK rule."""
    return ", ".join(f"'{value}'" for value in values)


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS users (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL,
    email    TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password TEXT NOT NULL,              -- stores a hash, never the real password
    role     TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('admin', 'student'))
);

CREATE TABLE IF NOT EXISTS events (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    event_name       TEXT NOT NULL,
    description      TEXT NOT NULL,
    category         TEXT NOT NULL CHECK (category IN ({_quoted(CATEGORIES)})),
    event_date       TEXT NOT NULL,      -- YYYY-MM-DD
    event_time       TEXT NOT NULL,      -- HH:MM (24 hour)
    venue            TEXT NOT NULL,
    max_participants INTEGER NOT NULL CHECK (max_participants > 0),
    status           TEXT NOT NULL DEFAULT 'Upcoming'
                     CHECK (status IN ({_quoted(STATUSES)}))
);

CREATE TABLE IF NOT EXISTS registrations (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL,
    event_id          INTEGER NOT NULL,
    registration_date TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (user_id)  REFERENCES users (id)  ON DELETE CASCADE,
    FOREIGN KEY (event_id) REFERENCES events (id) ON DELETE CASCADE,
    UNIQUE (user_id, event_id)           -- blocks duplicate registrations
);
"""

# (name, description, category, days from today, time, venue, seats, status)
SAMPLE_EVENTS = [
    ("CodeSprint 2K", "A two-hour competitive programming contest. Solve algorithm problems in C, C++, Java or Python. Prizes for the top three coders.",
     "Technical Events", 10, "10:00", "Computer Lab 2", 60, "Upcoming"),
    ("Tarang Cultural Night", "An evening of music, dance and theatre performed by students from every department.",
     "Cultural Events", 18, "17:30", "Main Auditorium", 300, "Upcoming"),
    ("Inter-Department Cricket Cup", "Knockout cricket tournament between departments. Register individually and your class coordinator will form teams.",
     "Sports Events", 25, "09:00", "College Sports Ground", 120, "Upcoming"),
    ("Git and GitHub Workshop", "Hands-on session on commits, branches, merging and pull requests. Bring your laptop with Git installed.",
     "Workshops", 5, "14:00", "Seminar Hall B", 40, "Upcoming"),
    ("Seminar on Artificial Intelligence", "Guest lecture on how AI is changing software engineering careers, followed by a question and answer session.",
     "Seminars", 0, "11:00", "Seminar Hall A", 150, "Ongoing"),
    ("HackNova 24-Hour Hackathon", "Build a working prototype in 24 hours in teams of up to four. Mentors and refreshments provided.",
     "Hackathons", 32, "09:00", "Innovation Centre", 100, "Upcoming"),
    ("Photography Club Meetup", "Monthly meetup with a campus photo walk and peer review of your best shots.",
     "Club Activities", -12, "16:00", "Library Lawn", 30, "Completed"),
]


def get_connection():
    """Open a new connection with named columns and foreign keys switched on."""
    connection = sqlite3.connect(DATABASE, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    """Create the tables and add sample data. Safe to run on every start."""
    connection = get_connection()
    try:
        connection.executescript(SCHEMA)

        # Demo accounts and events are added only to a brand new database.
        if connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            connection.executemany(
                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                [
                    ("College Admin", ADMIN_EMAIL,
                     generate_password_hash(ADMIN_PASSWORD), "admin"),
                    ("Demo Student", STUDENT_EMAIL,
                     generate_password_hash(STUDENT_PASSWORD), "student"),
                ],
            )
            today = date.today()
            connection.executemany(
                """INSERT INTO events (event_name, description, category, event_date,
                       event_time, venue, max_participants, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (name, text, category, (today + timedelta(days=offset)).isoformat(),
                     time, venue, seats, status)
                    for name, text, category, offset, time, venue, seats, status
                    in SAMPLE_EVENTS
                ],
            )
        connection.commit()
    finally:
        connection.close()


if __name__ == "__main__":
    init_db()
    print(f"Database ready: {DATABASE}")
