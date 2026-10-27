

import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "civictrust.db"

ALLOWED_STATUSES = {
    "Pending",
    "In Progress",
    "Resolved",
    "Rejected",
}


def get_connection():
    """Create and return a database connection."""
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    """Create tables and safely upgrade an existing database."""
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                citizen_name TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                location TEXT NOT NULL,
                image_path TEXT,
                status TEXT NOT NULL DEFAULT 'Pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(complaints)"
            ).fetchall()
        }

        if "resolution_details" not in columns:
            connection.execute("""
                ALTER TABLE complaints
                ADD COLUMN resolution_details TEXT
            """)

        if "resolved_at" not in columns:
            connection.execute("""
                ALTER TABLE complaints
                ADD COLUMN resolved_at TEXT
            """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS followups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (complaint_id)
                    REFERENCES complaints(id)
                    ON DELETE CASCADE
            )
        """)


def save_complaint(
    citizen_name,
    category,
    description,
    location,
    image_path=None,
):
    """Save a complaint and return its ID."""
    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO complaints (
                citizen_name, category, description,
                location, image_path
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            citizen_name, category, description,
            location, image_path,
        ))
        return cursor.lastrowid


def add_complaint(
    citizen_name,
    category,
    description,
    location,
    image_path=None,
):
    """Alternative name for saving a complaint."""
    return save_complaint(
        citizen_name, category, description,
        location, image_path,
    )


def get_all_complaints():
    """Return all complaints, newest first."""
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT * FROM complaints ORDER BY id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def get_complaint_by_id(complaint_id):
    """Return one complaint or None."""
    with get_connection() as connection:
        row = connection.execute("""
            SELECT * FROM complaints WHERE id = ?
        """, (complaint_id,)).fetchone()
        return dict(row) if row else None


def update_complaint_status(complaint_id, status):
    """Update status and resolution timestamp."""
    if status not in ALLOWED_STATUSES:
        raise ValueError("Invalid complaint status.")

    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE complaints
            SET status = ?,
                resolved_at = CASE
                    WHEN ? = 'Resolved'
                    THEN CURRENT_TIMESTAMP
                    ELSE NULL
                END
            WHERE id = ?
        """, (status, status, complaint_id))
        return cursor.rowcount > 0


def update_resolution_details(complaint_id, details):
    """Save resolution notes."""
    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE complaints
            SET resolution_details = ?
            WHERE id = ?
        """, (details, complaint_id))
        return cursor.rowcount > 0


def add_followup(complaint_id, message):
    """Add an update to an existing complaint."""
    if not message or not message.strip():
        raise ValueError("Follow-up message cannot be empty.")

    with get_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO followups (complaint_id, message)
            VALUES (?, ?)
        """, (complaint_id, message.strip()))
        return cursor.lastrowid


def get_followups(complaint_id):
    """Return follow-ups for a complaint."""
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT * FROM followups
            WHERE complaint_id = ?
            ORDER BY id ASC
        """, (complaint_id,)).fetchall()
        return [dict(row) for row in rows]


def get_dashboard_stats():
    """Return complaint counts for the dashboard."""
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT status, COUNT(*) AS total
            FROM complaints
            GROUP BY status
        """).fetchall()

        counts = {status: 0 for status in ALLOWED_STATUSES}
        for row in rows:
            counts[row["status"]] = row["total"]

        counts["total"] = sum(counts.values())
        return counts


init_db = initialize_database


if __name__ == "__main__":
    initialize_database()
    print("CivicTrust AI database initialized successfully.")
