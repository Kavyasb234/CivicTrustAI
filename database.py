
import sqlite3
from pathlib import Path

# Store the database in the project folder.
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "civictrust.db"


def get_connection():
    """Create and return a database connection."""
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    """Create the complaints table if it does not exist."""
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
            image_path,
        ))
        return cursor.lastrowid


def get_all_complaints():
    """Return all complaints, newest first."""
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT * FROM complaints ORDER BY id DESC
        """).fetchall()

        return [dict(row) for row in rows]


def update_complaint_status(complaint_id, status):
    """Update the status of a complaint."""
    allowed_statuses = {
        "Pending",
        "In Progress",
        "Resolved",
        "Rejected",
    }

    if status not in allowed_statuses:
        raise ValueError("Invalid complaint status.")

    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE complaints
            SET status = ?
            WHERE id = ?
        """, (status, complaint_id))

        return cursor.rowcount > 0


if __name__ == "__main__":
    initialize_database()
    print("CivicTrust AI database initialized successfully.")
