
import sqlite3
import json
from pathlib import Path
from contextlib import contextmanager


# --------------------------------------------------
# DATABASE CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "civictrust.db"

ALLOWED_STATUSES = {
    "Pending",
    "In Progress",
    "Resolved",
    "Rejected",
}

ALLOWED_REVIEW_STATUSES = {
    "Pending",
    "Approved",
    "Rejected",
}


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

def get_connection():
    """Create a database connection with foreign keys enabled."""
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def database_connection():
    """Open a database connection and always close it."""
    connection = get_connection()

    try:
        with connection:
            yield connection
    finally:
        connection.close()


# --------------------------------------------------
# INITIALIZE DATABASE AND CREATE TABLES
# --------------------------------------------------

def initialize_database():
    """Create database tables and safely add missing columns."""

    with database_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                citizen_name TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                location TEXT NOT NULL,
                image_path TEXT,
                status TEXT DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Add missing columns to existing complaints table.
        complaint_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(complaints)"
            ).fetchall()
        }

        if "resolution_details" not in complaint_columns:
            connection.execute("""
                ALTER TABLE complaints
                ADD COLUMN resolution_details TEXT
            """)

        if "resolved_at" not in complaint_columns:
            connection.execute("""
                ALTER TABLE complaints
                ADD COLUMN resolved_at TEXT
            """)

        # Follow-up messages.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS followups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (complaint_id)
                    REFERENCES complaints(id)
                    ON DELETE CASCADE
            )
        """)

        # Evidence submitted when a complaint is resolved.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS resolution_evidence (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                image_path TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                review_status TEXT DEFAULT 'Pending',
                FOREIGN KEY (complaint_id)
                    REFERENCES complaints(id)
                    ON DELETE CASCADE
            )
        """)

        # Evidence submitted during complaint follow-ups.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS followup_evidence (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                image_path TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                comparison_results TEXT,
                review_status TEXT DEFAULT 'Pending',
                FOREIGN KEY (complaint_id)
                    REFERENCES complaints(id)
                    ON DELETE CASCADE
            )
        """)


# --------------------------------------------------
# COMPLAINT FUNCTIONS
# --------------------------------------------------

def save_complaint(
    citizen_name,
    category,
    description,
    location,
    image_path=None
):
    """Save a new complaint and return its ID."""

    with database_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO complaints (
                citizen_name,
                category,
                description,
                location,
                image_path
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            citizen_name,
            category,
            description,
            location,
            image_path
        ))

        return cursor.lastrowid


def add_complaint(
    citizen_name,
    category,
    description,
    location,
    image_path=None
):
    """Compatibility alias for saving a complaint."""

    return save_complaint(
        citizen_name,
        category,
        description,
        location,
        image_path
    )


def get_all_complaints():
    """Retrieve all complaints, newest first."""

    with database_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM complaints
            ORDER BY created_at DESC, id DESC
        """).fetchall()

        return [dict(row) for row in rows]


def get_complaint_by_id(complaint_id):
    """Retrieve one complaint using its ID."""

    if (
        isinstance(complaint_id, bool)
        or not isinstance(complaint_id, int)
        or complaint_id <= 0
    ):
        return None

    with database_connection() as connection:
        row = connection.execute("""
            SELECT *
            FROM complaints
            WHERE id = ?
        """, (complaint_id,)).fetchone()

        return dict(row) if row else None


def update_complaint_status(complaint_id, status):
    """Update complaint status and resolved timestamp."""

    if status not in ALLOWED_STATUSES:
        raise ValueError("Invalid complaint status.")

    if (
        isinstance(complaint_id, bool)
        or not isinstance(complaint_id, int)
        or complaint_id <= 0
    ):
        return False

    with database_connection() as connection:
        cursor = connection.execute("""
            UPDATE complaints
            SET
                status = ?,
                resolved_at = CASE
                    WHEN ? = 'Resolved'
                    THEN CURRENT_TIMESTAMP
                    ELSE NULL
                END
            WHERE id = ?
        """, (status, status, complaint_id))

        return cursor.rowcount > 0


def update_resolution_details(complaint_id, details):
    """Save resolution details for a complaint."""

    if (
        isinstance(complaint_id, bool)
        or not isinstance(complaint_id, int)
        or complaint_id <= 0
    ):
        return False

    with database_connection() as connection:
        cursor = connection.execute("""
            UPDATE complaints
            SET resolution_details = ?
            WHERE id = ?
        """, (details, complaint_id))

        return cursor.rowcount > 0


def save_resolution(complaint_id, details):
    """Compatibility alias for saving resolution details."""

    return update_resolution_details(complaint_id, details)


# --------------------------------------------------
# FOLLOW-UP FUNCTIONS
# --------------------------------------------------

def add_followup(complaint_id, message):
    """Add a follow-up message to a complaint."""

    if not isinstance(message, str) or not message.strip():
        raise ValueError("Follow-up message cannot be empty.")

    if get_complaint_by_id(complaint_id) is None:
        raise ValueError("Invalid complaint ID.")

    with database_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO followups (complaint_id, message)
            VALUES (?, ?)
        """, (complaint_id, message.strip()))

        return cursor.lastrowid


def get_followups(complaint_id):
    """Retrieve all follow-up messages for a complaint."""

    if get_complaint_by_id(complaint_id) is None:
        return []

    with database_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM followups
            WHERE complaint_id = ?
            ORDER BY created_at ASC, id ASC
        """, (complaint_id,)).fetchall()

        return [dict(row) for row in rows]


# --------------------------------------------------
# EVIDENCE VALIDATION
# --------------------------------------------------

def _validate_evidence(complaint_id, image_path):
    """Check complaint ID and evidence image file."""

    if (
        isinstance(complaint_id, bool)
        or not isinstance(complaint_id, int)
        or complaint_id <= 0
    ):
        raise ValueError("Invalid complaint ID.")

    if not isinstance(image_path, str) or not image_path.strip():
        raise ValueError("Evidence image path cannot be empty.")

    if get_complaint_by_id(complaint_id) is None:
        raise ValueError("Complaint does not exist.")

    image_file = Path(image_path)

    if not image_file.is_absolute():
        image_file = BASE_DIR / image_file

    if not image_file.is_file():
        raise FileNotFoundError(
            f"Evidence image file does not exist: {image_path}"
        )


def _validate_review_status(review_status):
    """Check whether the evidence review status is allowed."""

    if review_status not in ALLOWED_REVIEW_STATUSES:
        raise ValueError("Invalid evidence review status.")


# --------------------------------------------------
# RESOLUTION EVIDENCE
# --------------------------------------------------

def save_resolution_evidence(
    complaint_id,
    image_path,
    review_status="Pending"
):
    """Save resolution evidence after validating the image."""

    _validate_evidence(complaint_id, image_path)
    _validate_review_status(review_status)

    with database_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO resolution_evidence (
                complaint_id,
                image_path,
                review_status
            )
            VALUES (?, ?, ?)
        """, (complaint_id, image_path, review_status))

        return cursor.lastrowid


# --------------------------------------------------
# FOLLOW-UP EVIDENCE
# --------------------------------------------------

def save_followup_evidence(
    complaint_id,
    image_path,
    comparison_results=None,
    review_status="Pending"
):
    """Save follow-up evidence and comparison results."""

    _validate_evidence(complaint_id, image_path)
    _validate_review_status(review_status)

    if isinstance(comparison_results, (dict, list)):
        comparison_results = json.dumps(comparison_results)

    with database_connection() as connection:
        cursor = connection.execute("""
            INSERT INTO followup_evidence (
                complaint_id,
                image_path,
                comparison_results,
                review_status
            )
            VALUES (?, ?, ?, ?)
        """, (
            complaint_id,
            image_path,
            comparison_results,
            review_status
        ))

        return cursor.lastrowid


# --------------------------------------------------
# RETRIEVE EVIDENCE
# --------------------------------------------------

def get_evidence_for_complaint(complaint_id):
    """Retrieve all evidence linked to a complaint."""

    if get_complaint_by_id(complaint_id) is None:
        return {
            "resolution_evidence": [],
            "followup_evidence": []
        }

    with database_connection() as connection:

        resolution_rows = connection.execute("""
            SELECT *
            FROM resolution_evidence
            WHERE complaint_id = ?
            ORDER BY created_at ASC, id ASC
        """, (complaint_id,)).fetchall()

        followup_rows = connection.execute("""
            SELECT *
            FROM followup_evidence
            WHERE complaint_id = ?
            ORDER BY created_at ASC, id ASC
        """, (complaint_id,)).fetchall()

        return {
            "resolution_evidence": [
                dict(row) for row in resolution_rows
            ],
            "followup_evidence": [
                dict(row) for row in followup_rows
            ]
        }


# --------------------------------------------------
# DASHBOARD STATISTICS
# --------------------------------------------------

def get_dashboard_stats():
    """Get total complaints and complaint counts by status."""

    with database_connection() as connection:

        total = connection.execute("""
            SELECT COUNT(*) AS count
            FROM complaints
        """).fetchone()["count"]

        rows = connection.execute("""
            SELECT status, COUNT(*) AS count
            FROM complaints
            GROUP BY status
        """).fetchall()

        stats = {
            "total": total,
            "Pending": 0,
            "In Progress": 0,
            "Resolved": 0,
            "Rejected": 0
        }

        for row in rows:
            stats[row["status"]] = row["count"]

        return stats


# --------------------------------------------------
# COMPATIBILITY ALIAS
# --------------------------------------------------

init_db = initialize_database


# --------------------------------------------------
# RUN DATABASE INITIALIZATION
# --------------------------------------------------

if __name__ == "__main__":
    initialize_database()
    print("Database initialized successfully.")
