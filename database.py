import sqlite3
import hashlib
import secrets
import uuid
import json
import math


from pathlib import Path
from contextlib import contextmanager


# ============================================================
# 1. DATABASE CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "civictrust.db"

PASSWORD_ITERATIONS = 310000

ALLOWED_STATUSES = [
    "Pending",
    "In Progress",
    "Awaiting Citizen Confirmation",
    "Resolved",
    "Rejected"
]

ALLOWED_VISIBILITY = [
    "Public",
    "Private"
]

CATEGORY_DEPARTMENTS = {
    "Pothole": "Road Maintenance Department",
    "Garbage": "Sanitation Department",
    "Drainage": "Drainage Department",
    "Water Leakage": "Water Supply Department",
    "Other": "General Civic Department"
}


# ============================================================
# 2. DATABASE CONNECTION
# ============================================================

@contextmanager
def get_connection():

    connection = sqlite3.connect(
        DB_PATH,
        timeout=30
    )

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ============================================================
# 3. PASSWORD SECURITY
# ============================================================

def hash_password(password):

    if not password or len(password) < 8:
        raise ValueError(
            "Password must contain at least 8 characters."
        )

    salt = secrets.token_bytes(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS
    )

    return salt.hex() + "$" + password_hash.hex()


def verify_password(password, stored_hash):

    try:

        salt_hex, original_hash = stored_hash.split("$")

        salt = bytes.fromhex(salt_hex)

        calculated_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            PASSWORD_ITERATIONS
        )

        return secrets.compare_digest(
            calculated_hash.hex(),
            original_hash
        )

    except (ValueError, TypeError, AttributeError):
        return False


# ============================================================
# 4. DATABASE MIGRATION HELPERS
# ============================================================

def get_table_columns(connection, table_name):

    rows = connection.execute(
        f"PRAGMA table_info({table_name})"
    ).fetchall()

    return {
        row["name"]
        for row in rows
    }


def add_missing_columns(
    connection,
    table_name,
    columns
):

    existing = get_table_columns(
        connection,
        table_name
    )

    for column_name, definition in columns.items():

        if column_name not in existing:

            connection.execute(
                f"ALTER TABLE {table_name} "
                f"ADD COLUMN {column_name} {definition}"
            )


# ============================================================
# 5. DATABASE INITIALIZATION
# ============================================================

def initialize_database():

    with get_connection() as connection:

        # ----------------------------------------------------
        # CITIZENS
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                name TEXT NOT NULL,

                email TEXT NOT NULL UNIQUE,

                password_hash TEXT NOT NULL,

                phone TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # ----------------------------------------------------
        # OFFICERS
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS officers (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                name TEXT NOT NULL,

                email TEXT NOT NULL UNIQUE,

                password_hash TEXT NOT NULL,

                authority_type TEXT,

                department TEXT,

                designation TEXT,

                jurisdiction TEXT,

                active INTEGER DEFAULT 1,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        add_missing_columns(
            connection,
            "officers",
            {
                "authority_type": "TEXT",
                "department": "TEXT",
                "designation": "TEXT",
                "jurisdiction": "TEXT",
                "active": "INTEGER DEFAULT 1"
            }
        )

        # Existing officer records are preserved; no automatic field swapping.

        # ----------------------------------------------------
        # COMPLAINTS
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS complaints (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                public_id TEXT UNIQUE,

                citizen_name TEXT NOT NULL,

                user_id INTEGER,

                category TEXT NOT NULL,

                description TEXT NOT NULL,

                location TEXT NOT NULL,

                image_path TEXT,

                latitude REAL,

                longitude REAL,

                visibility TEXT DEFAULT 'Private',

                status TEXT DEFAULT 'Pending',

                ai_category TEXT,

                ai_confidence REAL,

                assigned_authority TEXT,

                assigned_department TEXT,

                assigned_jurisdiction TEXT,

                assigned_officer_id INTEGER,

                priority_score INTEGER DEFAULT 0,

                severity_score INTEGER DEFAULT 50,

                resolution_details TEXT,

                resolution_submitted_at TEXT,

                citizen_confirmed_at TEXT,

                resolved_at TEXT,

                resolution_failure_count INTEGER DEFAULT 0,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(user_id)
                    REFERENCES users(id),

                FOREIGN KEY(assigned_officer_id)
                    REFERENCES officers(id)
            )
        """)

        add_missing_columns(
            connection,
            "complaints",
            {
                "public_id": "TEXT",
                "citizen_name": "TEXT",
                "user_id": "INTEGER",
                "category": "TEXT",
                "description": "TEXT",
                "location": "TEXT",
                "image_path": "TEXT",
                "latitude": "REAL",
                "longitude": "REAL",
                "visibility": "TEXT DEFAULT 'Private'",
                "status": "TEXT DEFAULT 'Pending'",
                "ai_category": "TEXT",
                "ai_confidence": "REAL",
                "assigned_authority": "TEXT",
                "assigned_department": "TEXT",
                "assigned_jurisdiction": "TEXT",
                "assigned_officer_id": "INTEGER",
                "priority_score": "INTEGER DEFAULT 0",
                "severity_score": "INTEGER DEFAULT 50",
                "resolution_details": "TEXT",
                "resolution_submitted_at": "TEXT",
                "citizen_confirmed_at": "TEXT",
                "resolved_at": "TEXT",
                "resolution_failure_count": "INTEGER DEFAULT 0"
            }
        )

        # Generate public IDs for old complaints.

        old_complaints = connection.execute("""
            SELECT id
            FROM complaints
            WHERE public_id IS NULL
        """).fetchall()

        for complaint in old_complaints:

            public_id = (
                "CT-" + uuid.uuid4().hex[:10].upper()
            )

            connection.execute("""
                UPDATE complaints
                SET public_id = ?
                WHERE id = ?
            """, (
                public_id,
                complaint["id"]
            ))

        # Add missing departments to old complaints.

        for category, department in CATEGORY_DEPARTMENTS.items():

            connection.execute("""
                UPDATE complaints
                SET assigned_department = ?
                WHERE category = ?
                AND assigned_department IS NULL
            """, (
                department,
                category
            ))

        # ----------------------------------------------------
        # COMMUNITY SUPPORT
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS supports (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                complaint_id INTEGER NOT NULL,

                user_id INTEGER NOT NULL,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                UNIQUE(complaint_id, user_id),

                FOREIGN KEY(complaint_id)
                    REFERENCES complaints(id),

                FOREIGN KEY(user_id)
                    REFERENCES users(id)
            )
        """)

        # ----------------------------------------------------
        # COMMUNITY COMMENTS
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS comments (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                complaint_id INTEGER NOT NULL,

                user_id INTEGER NOT NULL,

                message TEXT NOT NULL,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(complaint_id)
                    REFERENCES complaints(id),

                FOREIGN KEY(user_id)
                    REFERENCES users(id)
            )
        """)

        # ----------------------------------------------------
        # COMPLAINT FOLLOWUPS
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS followups (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                complaint_id INTEGER NOT NULL,

                message TEXT NOT NULL,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(complaint_id)
                    REFERENCES complaints(id)
            )
        """)

        # ----------------------------------------------------
        # RESOLUTION EVIDENCE
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS resolution_evidence (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                complaint_id INTEGER NOT NULL,

                officer_id INTEGER,

                image_path TEXT NOT NULL,

                comparison_results TEXT,

                review_status TEXT DEFAULT 'Pending',

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(complaint_id)
                    REFERENCES complaints(id),

                FOREIGN KEY(officer_id)
                    REFERENCES officers(id)
            )
        """)

        # ----------------------------------------------------
        # FOLLOWUP EVIDENCE
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS followup_evidence (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                complaint_id INTEGER NOT NULL,

                image_path TEXT NOT NULL,

                comparison_results TEXT,

                review_status TEXT DEFAULT 'Pending',

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(complaint_id)
                    REFERENCES complaints(id)
            )
        """)

        # ----------------------------------------------------
        # CITIZEN RESOLUTION CONFIRMATION
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS resolution_confirmations (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                complaint_id INTEGER NOT NULL,

                user_id INTEGER NOT NULL,

                is_resolved INTEGER NOT NULL,

                reason TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(complaint_id)
                    REFERENCES complaints(id),

                FOREIGN KEY(user_id)
                    REFERENCES users(id)
            )
        """)

        # ----------------------------------------------------
        # PRIORITY HISTORY
        # ----------------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS priority_history (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                complaint_id INTEGER NOT NULL,

                priority_score INTEGER,

                support_score INTEGER,

                severity_score INTEGER,

                recurrence_score INTEGER,

                failure_score INTEGER,

                age_score INTEGER,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(complaint_id)
                    REFERENCES complaints(id)
            )
        """)

        # ----------------------------------------------------
        # INDEXES
        # ----------------------------------------------------

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_complaints_user
            ON complaints(user_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_complaints_status
            ON complaints(status)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_complaints_officer
            ON complaints(assigned_officer_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_complaints_visibility
            ON complaints(visibility)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_complaints_department
            ON complaints(assigned_department)
        """)

    print("CivicTrust AI database initialized successfully.")


# ============================================================
# 6. CITIZEN REGISTRATION
# ============================================================

def register_citizen(
    name,
    email,
    password,
    phone=None
):

    name = name.strip()
    email = email.strip().lower()

    if not name:
        raise ValueError("Name is required.")

    if "@" not in email or "." not in email:
        raise ValueError("Enter a valid email address.")

    password_hash = hash_password(password)

    with get_connection() as connection:

        cursor = connection.execute("""
            INSERT INTO users (
                name,
                email,
                password_hash,
                phone
            )
            VALUES (?, ?, ?, ?)
        """, (
            name,
            email,
            password_hash,
            phone
        ))

        return cursor.lastrowid


# ============================================================
# 7. CITIZEN AUTHENTICATION
# ============================================================

def authenticate_citizen(
    email,
    password
):

    email = email.strip().lower()

    with get_connection() as connection:

        user = connection.execute("""
            SELECT *
            FROM users
            WHERE email = ?
        """, (email,)).fetchone()

        if user and verify_password(
            password,
            user["password_hash"]
        ):

            return {
                
    "id": user["id"],
    "name": user["name"],
    "email": user["email"],
    "phone": None,
    "role": "citizen"

            }

        return None


# ============================================================
# 8. GET CITIZEN PROFILE
# ============================================================

def get_citizen_by_id(user_id):

    with get_connection() as connection:

        user = connection.execute("""
            SELECT
                id,
                name,
                email,
                phone,
                created_at
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()

        return dict(user) if user else None


# ============================================================
# 9. OFFICER ACCOUNT CREATION
# ============================================================

def create_officer(
    name,
    email,
    password,
    authority_type,
    department,
    designation,
    jurisdiction
):

    name = name.strip()
    email = email.strip().lower()

    if not name:
        raise ValueError("Officer name is required.")

    if "@" not in email:
        raise ValueError("Enter a valid email address.")

    if not authority_type:
        raise ValueError("Authority type is required.")

    if not department:
        raise ValueError("Department is required.")

    if not jurisdiction:
        raise ValueError("Jurisdiction is required.")

    password_hash = hash_password(password)

    with get_connection() as connection:

        cursor = connection.execute("""
            INSERT INTO officers (
                name,
                email,
                password_hash,
                authority_type,
                department,
                designation,
                jurisdiction
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            name,
            email,
            password_hash,
            authority_type,
            department,
            designation,
            jurisdiction
        ))

        return cursor.lastrowid


# ============================================================
# 10. OFFICER AUTHENTICATION
# ============================================================

def authenticate_officer(
    email,
    password
):

    email = email.strip().lower()

    with get_connection() as connection:

        officer = connection.execute("""
            SELECT *
            FROM officers
            WHERE email = ?
            AND active = 1
        """, (email,)).fetchone()

        if officer and verify_password(
            password,
            officer["password_hash"]
        ):

            return {
                "id": officer["id"],
                "name": officer["name"],
                "email": officer["email"],
                "authority_type": officer["authority_type"],
                "department": officer["department"],
                "designation": officer["designation"],
                "jurisdiction": officer["jurisdiction"],
                "role": "officer"
            }

        return None


# ============================================================
# 11. GET OFFICERS
# ============================================================

def get_all_officers(active_only=True):

    with get_connection() as connection:

        query = """
            SELECT
                id,
                name,
                email,
                authority_type,
                department,
                designation,
                jurisdiction,
                active,
                created_at
            FROM officers
        """

        if active_only:
            query += " WHERE active = 1"

        query += " ORDER BY name"

        rows = connection.execute(query).fetchall()

        return [dict(row) for row in rows]


def get_officer_by_id(officer_id):

    with get_connection() as connection:

        officer = connection.execute("""
            SELECT
                id,
                name,
                email,
                authority_type,
                department,
                designation,
                jurisdiction,
                active
            FROM officers
            WHERE id = ?
        """, (officer_id,)).fetchone()

        return dict(officer) if officer else None


# ============================================================
# 12. UPDATE OFFICER STATUS
# ============================================================

def update_officer_status(
    officer_id,
    active
):

    with get_connection() as connection:

        cursor = connection.execute("""
            UPDATE officers
            SET active = ?
            WHERE id = ?
        """, (
            1 if active else 0,
            officer_id
        ))

        return cursor.rowcount > 0


# ============================================================
# 13. COMPLAINT PRIORITY CALCULATION
# ============================================================

def calculate_priority_score(
    complaint_id,
    severity_score=50
):

    severity_score = max(
        0,
        min(int(severity_score), 100)
    )

    with get_connection() as connection:

        complaint = connection.execute("""
            SELECT *
            FROM complaints
            WHERE id = ?
        """, (complaint_id,)).fetchone()

        if not complaint:
            raise ValueError("Complaint not found.")

        # Citizen support.

        support_count = connection.execute("""
            SELECT COUNT(*)
            FROM supports
            WHERE complaint_id = ?
        """, (complaint_id,)).fetchone()[0]

        support_score = min(
            support_count * 5,
            100
        )

        # Repeated complaints at the same location.

        recurrence_count = connection.execute("""
            SELECT COUNT(*)
            FROM complaints
            WHERE category = ?
            AND LOWER(TRIM(location)) = LOWER(TRIM(?))
            AND id != ?
        """, (
            complaint["category"],
            complaint["location"],
            complaint_id
        )).fetchone()[0]

        recurrence_score = min(
            recurrence_count * 20,
            100
        )

        # Previous resolution failures.

        failure_count = complaint[
            "resolution_failure_count"
        ] or 0

        failure_score = min(
            failure_count * 25,
            100
        )

        # Complaint age.

        age_days = connection.execute("""
            SELECT MAX(
                0,
                CAST(
                    julianday('now') -
                    julianday(created_at)
                    AS INTEGER
                )
            )
            FROM complaints
            WHERE id = ?
        """, (complaint_id,)).fetchone()[0] or 0

        age_score = min(
            age_days * 5,
            100
        )

        # Weighted score.

        priority_score = round(
            support_score * 0.25
            +
            severity_score * 0.30
            +
            recurrence_score * 0.20
            +
            failure_score * 0.15
            +
            age_score * 0.10
        )

        if severity_score >= 90:
            priority_score = max(
                priority_score,
                80
            )

        connection.execute("""
            UPDATE complaints
            SET priority_score = ?,
                severity_score = ?
            WHERE id = ?
        """, (
            priority_score,
            severity_score,
            complaint_id
        ))

        connection.execute("""
            INSERT INTO priority_history (
                complaint_id,
                priority_score,
                support_score,
                severity_score,
                recurrence_score,
                failure_score,
                age_score
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            complaint_id,
            priority_score,
            support_score,
            severity_score,
            recurrence_score,
            failure_score,
            age_score
        ))

        return {
            "priority_score": priority_score,
            "support_score": support_score,
            "severity_score": severity_score,
            "recurrence_score": recurrence_score,
            "failure_score": failure_score,
            "age_score": age_score
        }


# ============================================================
# END OF PART 1
# ============================================================
# ============================================================
# 14. AUTOMATIC OFFICER ASSIGNMENT
# ============================================================

def assign_complaint_to_officer(complaint_id):
    """Assign only when authority, department and area match an active officer.
    Otherwise retain the complaint in the General Civic queue.
    """
    with get_connection() as connection:
        complaint = connection.execute("SELECT * FROM complaints WHERE id=?", (complaint_id,)).fetchone()
        if not complaint:
            raise ValueError("Complaint not found.")
        authority = (complaint["assigned_authority"] or "").strip()
        department = (complaint["assigned_department"] or "").strip()
        area = (complaint["assigned_jurisdiction"] or complaint["location"] or "").strip()
        if not authority:
            authority = "BBMP"
            connection.execute("UPDATE complaints SET assigned_authority=? WHERE id=?", (authority, complaint_id))
        # Do not route GPS-less complaints to a random officer: the citizen's
        # manually entered area is the jurisdiction key.
        officer = connection.execute("""
            SELECT o.id, COUNT(c.id) AS active_load
            FROM officers o
            LEFT JOIN complaints c ON c.assigned_officer_id=o.id
                AND c.status NOT IN ('Resolved','Rejected')
            WHERE o.active=1
              AND LOWER(TRIM(COALESCE(o.authority_type,'')))=LOWER(TRIM(?))
              AND LOWER(TRIM(COALESCE(o.department,'')))=LOWER(TRIM(?))
              AND LOWER(TRIM(COALESCE(o.jurisdiction,'')))=LOWER(TRIM(?))
            GROUP BY o.id ORDER BY active_load ASC, o.id ASC LIMIT 1
        """, (authority, department, area)).fetchone()
        if officer:
            connection.execute("UPDATE complaints SET assigned_officer_id=? WHERE id=?", (officer["id"], complaint_id))
            return officer["id"]
        # Preserve category department; leave it unassigned for central review.
        connection.execute("UPDATE complaints SET assigned_officer_id=NULL WHERE id=?", (complaint_id,))
        return None


def reassign_unassigned_complaints():

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT id
            FROM complaints
            WHERE assigned_officer_id IS NULL
            AND status NOT IN ('Resolved', 'Rejected')
            ORDER BY priority_score DESC
        """).fetchall()

        complaint_ids = [
            row["id"] for row in rows
        ]

    results = {}

    for complaint_id in complaint_ids:

        results[complaint_id] = (
            assign_complaint_to_officer(complaint_id)
        )

    return results


# ============================================================
# 15. SAVE NEW COMPLAINT
# ============================================================

def save_complaint(
    citizen_name,
    category,
    description,
    location,
    image_path=None,
    user_id=None,
    visibility="Private",
    latitude=None,
    longitude=None,
    authority_type=None,
    jurisdiction=None,
    ai_category=None,
    ai_confidence=None,
    severity_score=50
):

    if not citizen_name or not citizen_name.strip():
        raise ValueError("Citizen name is required.")

    if category not in CATEGORY_DEPARTMENTS:
        raise ValueError("Invalid complaint category.")

    if not description or not description.strip():
        raise ValueError("Complaint description is required.")

    if not location or not location.strip():
        raise ValueError("Complaint location is required.")

    if visibility not in ALLOWED_VISIBILITY:
        raise ValueError("Invalid complaint visibility.")

    if latitude is not None:
        latitude = float(latitude)

        if not -90 <= latitude <= 90:
            raise ValueError("Invalid latitude.")

    if longitude is not None:
        longitude = float(longitude)

        if not -180 <= longitude <= 180:
            raise ValueError("Invalid longitude.")

    if ai_confidence is not None:
        ai_confidence = float(ai_confidence)

        if not 0 <= ai_confidence <= 1:
            raise ValueError(
                "AI confidence must be between 0 and 1."
            )

    department = CATEGORY_DEPARTMENTS[category]

    public_id = (
        "CT-" + uuid.uuid4().hex[:10].upper()
    )

    with get_connection() as connection:

        cursor = connection.execute("""
            INSERT INTO complaints (
                public_id,
                citizen_name,
                user_id,
                category,
                description,
                location,
                image_path,
                latitude,
                longitude,
                visibility,
                status,
                ai_category,
                ai_confidence,
                assigned_authority,
                assigned_department,
                assigned_jurisdiction,
                severity_score
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            public_id,
            citizen_name.strip(),
            user_id,
            category,
            description.strip(),
            location.strip(),
            image_path,
            latitude,
            longitude,
            visibility,
            "Pending",
            ai_category,
            ai_confidence,
            authority_type,
            department,
            jurisdiction,
            max(0, min(int(severity_score), 100))
        ))

        complaint_id = cursor.lastrowid

    calculate_priority_score(
        complaint_id,
        severity_score
    )

    assign_complaint_to_officer(
        complaint_id
    )

    return public_id


# ============================================================
# 16. GET COMPLAINTS
# ============================================================

def get_all_complaints():

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM complaints
            ORDER BY priority_score DESC, id DESC
        """).fetchall()

        return [dict(row) for row in rows]


def get_complaint_by_id(complaint_id):

    with get_connection() as connection:

        row = connection.execute("""
            SELECT *
            FROM complaints
            WHERE id = ?
        """, (complaint_id,)).fetchone()

        return dict(row) if row else None


def get_complaint_by_public_id(public_id):

    with get_connection() as connection:

        row = connection.execute("""
            SELECT *
            FROM complaints
            WHERE public_id = ?
        """, (public_id,)).fetchone()

        return dict(row) if row else None


# ============================================================
# 17. CITIZEN COMPLAINT HISTORY
# ============================================================

def get_user_complaints(user_id):

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM complaints
            WHERE user_id = ?
            ORDER BY id DESC
        """, (user_id,)).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# 18. OFFICER COMPLAINTS
# ============================================================



def configure_kengeri_sanitation_officer(officer_id=1):
    """Configure an existing officer account as BBMP Sanitation / Kengeri."""
    with get_connection() as connection:
        row = connection.execute("SELECT id,name FROM officers WHERE id=?", (officer_id,)).fetchone()
        if not row:
            raise ValueError("Officer account not found.")
        connection.execute("""
            UPDATE officers SET authority_type='BBMP', department='Sanitation Department',
                designation='Sanitation Officer', jurisdiction='Kengeri', active=1
            WHERE id=?
        """, (officer_id,))
    return True

def get_officer_complaints(officer_id):
    with get_connection() as connection:
        officer = connection.execute(
            "SELECT * FROM officers WHERE id=? AND active=1", (officer_id,)
        ).fetchone()
        if not officer:
            return []
        if (officer["department"] or "").strip().lower() == "general civic department":
            rows = connection.execute("""
                SELECT * FROM complaints
                WHERE assigned_department='General Civic Department'
                  AND assigned_officer_id IS NULL
                  AND LOWER(TRIM(COALESCE(assigned_authority,'')))=LOWER(TRIM(?))
                ORDER BY priority_score DESC, id DESC
            """, (officer["authority_type"],)).fetchall()
        else:
            rows = connection.execute("""
                SELECT * FROM complaints
                WHERE assigned_officer_id=?
                ORDER BY priority_score DESC, id DESC
            """, (officer_id,)).fetchall()
        return [dict(row) for row in rows]


# ============================================================
# 19. UPDATE COMPLAINT STATUS
# ============================================================

def update_complaint_status(
    complaint_id,
    status
):

    if status not in ALLOWED_STATUSES:
        raise ValueError("Invalid complaint status.")

    if status == "Resolved":
        raise ValueError(
            "Citizen confirmation is required to resolve a complaint."
        )

    with get_connection() as connection:

        cursor = connection.execute("""
            UPDATE complaints
            SET status = ?
            WHERE id = ?
        """, (
            status,
            complaint_id
        ))

        return cursor.rowcount > 0


# ============================================================
# 20. UPDATE RESOLUTION DETAILS
# ============================================================

def update_resolution_details(
    complaint_id,
    details
):

    with get_connection() as connection:

        cursor = connection.execute("""
            UPDATE complaints
            SET resolution_details = ?
            WHERE id = ?
        """, (
            details,
            complaint_id
        ))

        return cursor.rowcount > 0


# ============================================================
# 21. COMMUNITY FEED
# ============================================================

def get_public_feed():

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT
                c.id,
                c.public_id,
                c.category,
                c.description,
                c.location,
                c.image_path,
                c.status,
                c.created_at,
                c.priority_score,

                (
                    SELECT COUNT(*)
                    FROM supports s
                    WHERE s.complaint_id = c.id
                ) AS support_count,

                (
                    SELECT COUNT(*)
                    FROM comments cm
                    WHERE cm.complaint_id = c.id
                ) AS comment_count

            FROM complaints c

            WHERE c.visibility = 'Public'

            ORDER BY c.created_at DESC
        """).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# 22. COMMUNITY SUPPORT
# ============================================================

def toggle_support(
    complaint_id,
    user_id
):

    with get_connection() as connection:

        complaint = connection.execute("""
            SELECT visibility
            FROM complaints
            WHERE id = ?
        """, (complaint_id,)).fetchone()

        if not complaint:
            raise ValueError("Complaint not found.")

        if complaint["visibility"] != "Public":
            raise ValueError(
                "Private complaints cannot receive support."
            )

        existing = connection.execute("""
            SELECT id
            FROM supports
            WHERE complaint_id = ?
            AND user_id = ?
        """, (
            complaint_id,
            user_id
        )).fetchone()

        if existing:

            connection.execute("""
                DELETE FROM supports
                WHERE complaint_id = ?
                AND user_id = ?
            """, (
                complaint_id,
                user_id
            ))

            added = False

        else:

            connection.execute("""
                INSERT INTO supports (
                    complaint_id,
                    user_id
                )
                VALUES (?, ?)
            """, (
                complaint_id,
                user_id
            ))

            added = True

    calculate_priority_score(complaint_id)

    return added


def get_support_count(complaint_id):

    with get_connection() as connection:

        return connection.execute("""
            SELECT COUNT(*)
            FROM supports
            WHERE complaint_id = ?
        """, (complaint_id,)).fetchone()[0]


def user_has_supported(
    complaint_id,
    user_id
):

    with get_connection() as connection:

        row = connection.execute("""
            SELECT id
            FROM supports
            WHERE complaint_id = ?
            AND user_id = ?
        """, (
            complaint_id,
            user_id
        )).fetchone()

        return row is not None


# ============================================================
# 23. COMMUNITY COMMENTS
# ============================================================

def add_comment(
    complaint_id,
    user_id,
    message
):

    if not message or not message.strip():
        raise ValueError("Comment cannot be empty.")

    with get_connection() as connection:

        complaint = connection.execute("""
            SELECT visibility
            FROM complaints
            WHERE id = ?
        """, (complaint_id,)).fetchone()

        if not complaint:
            raise ValueError("Complaint not found.")

        if complaint["visibility"] != "Public":
            raise ValueError(
                "Comments are disabled for private complaints."
            )

        cursor = connection.execute("""
            INSERT INTO comments (
                complaint_id,
                user_id,
                message
            )
            VALUES (?, ?, ?)
        """, (
            complaint_id,
            user_id,
            message.strip()
        ))

        return cursor.lastrowid


def get_comments(complaint_id):

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT
                cm.id,
                cm.complaint_id,
                cm.user_id,
                cm.message,
                cm.created_at,
                u.name AS citizen_name

            FROM comments cm

            JOIN users u
                ON cm.user_id = u.id

            WHERE cm.complaint_id = ?

            ORDER BY cm.id ASC
        """, (complaint_id,)).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# 24. DISTANCE CALCULATION
# ============================================================

def calculate_distance(
    lat1,
    lon1,
    lat2,
    lon2
):

    earth_radius = 6371

    lat1 = math.radians(float(lat1))
    lon1 = math.radians(float(lon1))

    lat2 = math.radians(float(lat2))
    lon2 = math.radians(float(lon2))

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        +
        math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    c = 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a)
    )

    return earth_radius * c


# ============================================================
# 25. NEARBY PUBLIC COMPLAINTS
# ============================================================

def get_nearby_public_complaints(
    latitude,
    longitude,
    radius_km=3
):

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT
                id,
                public_id,
                category,
                description,
                location,
                image_path,
                status,
                created_at,
                latitude,
                longitude
            FROM complaints
            WHERE visibility = 'Public'
            AND latitude IS NOT NULL
            AND longitude IS NOT NULL
        """).fetchall()

    nearby = []

    for row in rows:

        complaint = dict(row)

        distance = calculate_distance(
            latitude,
            longitude,
            complaint["latitude"],
            complaint["longitude"]
        )

        if distance <= radius_km:

            complaint["distance_km"] = round(
                distance,
                2
            )

            # Hide exact coordinates in returned data.

            complaint.pop("latitude", None)
            complaint.pop("longitude", None)

            nearby.append(complaint)

    nearby.sort(
        key=lambda item: item["distance_km"]
    )

    return nearby


# ============================================================
# 26. FOLLOW-UP MESSAGES
# ============================================================

def add_followup(
    complaint_id,
    message
):

    if not message or not message.strip():
        raise ValueError("Follow-up message is required.")

    with get_connection() as connection:

        cursor = connection.execute("""
            INSERT INTO followups (
                complaint_id,
                message
            )
            VALUES (?, ?)
        """, (
            complaint_id,
            message.strip()
        ))

        return cursor.lastrowid


def get_followups(complaint_id):

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM followups
            WHERE complaint_id = ?
            ORDER BY id ASC
        """, (complaint_id,)).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# 27. IMAGE COMPARISON
# ============================================================

def compare_resolution_images(
    original_image_path,
    resolution_image_path
):

    if not Path(original_image_path).is_file():
        raise ValueError("Original image not found.")

    if not Path(resolution_image_path).is_file():
        raise ValueError("Resolution image not found.")

    try:

        import numpy as np

        from PIL import Image

        original = Image.open(
            original_image_path
        ).convert("RGB")

        resolution = Image.open(
            resolution_image_path
        ).convert("RGB")

        original = original.resize((256, 256))
        resolution = resolution.resize((256, 256))

        def perceptual_hash(image):
            gray = np.asarray(
                image.convert("L").resize((32, 32)),
                dtype=np.float64
            )

            indices = np.arange(32)
            frequencies = np.arange(32)
            basis = np.sqrt(2 / 32) * np.cos(
                np.pi * (indices[:, None] + 0.5)
                * frequencies[None, :] / 32
            )
            basis[:, 0] = np.sqrt(1 / 32)

            dct = basis.T @ gray @ basis
            low_frequency = dct[:8, :8]
            median = np.median(low_frequency[1:, 1:].flatten())
            return (
                (low_frequency > median)
                .flatten()
                .astype(np.uint8)
            )

        original_hash = perceptual_hash(original)
        resolution_hash = perceptual_hash(resolution)
        hash_distance = int(
            np.count_nonzero(original_hash != resolution_hash)
        )

        phash_similarity = max(
            0,
            1 - hash_distance / 64
        )

        original_array = np.array(original)
        resolution_array = np.array(resolution)

        original_mean = np.mean(original_array, axis=(0, 1))
        resolution_mean = np.mean(resolution_array, axis=(0, 1))
        original_variance = np.var(original_array, axis=(0, 1))
        resolution_variance = np.var(resolution_array, axis=(0, 1))
        covariance = np.mean(
            (original_array - original_mean)
            * (resolution_array - resolution_mean),
            axis=(0, 1)
        )

        c1 = (0.01 * 255) ** 2
        c2 = (0.03 * 255) ** 2
        ssim_score = np.mean(
            ((2 * original_mean * resolution_mean + c1)
             * (2 * covariance + c2))
            / ((original_mean ** 2 + resolution_mean ** 2 + c1)
               * (original_variance + resolution_variance + c2))
        )

        return {
            "phash_distance": int(hash_distance),

            "phash_similarity": round(
                float(phash_similarity),
                4
            ),

            "ssim_similarity": round(
                float(ssim_score),
                4
            ),

            "note": (
                "Image similarity does not independently "
                "prove issue resolution."
            )
        }

    except ImportError as error:

        raise ImportError(
            "Required packages: Pillow, ImageHash and numpy."
        ) from error


# ============================================================
# 28. SAVE RESOLUTION EVIDENCE
# ============================================================

def save_resolution_evidence(
    complaint_id,
    officer_id,
    image_path,
    comparison_results
):

    if not Path(image_path).is_file():
        raise ValueError("Evidence image not found.")

    if isinstance(comparison_results, (dict, list)):
        comparison_results = json.dumps(
            comparison_results
        )

    with get_connection() as connection:

        cursor = connection.execute("""
            INSERT INTO resolution_evidence (
                complaint_id,
                officer_id,
                image_path,
                comparison_results,
                review_status
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            complaint_id,
            officer_id,
            str(image_path),
            comparison_results,
            "Pending"
        ))

        return cursor.lastrowid


# ============================================================
# 29. SUBMIT RESOLUTION FOR CITIZEN CONFIRMATION
# ============================================================

def submit_resolution_for_confirmation(
    complaint_id,
    officer_id,
    image_path,
    comparison_results
):

    if not Path(image_path).is_file():
        raise ValueError("Evidence image not found.")

    if isinstance(comparison_results, (dict, list)):
        comparison_results = json.dumps(
            comparison_results
        )

    with get_connection() as connection:

        officer = connection.execute("""
            SELECT *
            FROM officers
            WHERE id = ?
            AND active = 1
        """, (officer_id,)).fetchone()

        if not officer:
            raise PermissionError("Invalid officer.")

        complaint = connection.execute("""
            SELECT *
            FROM complaints
            WHERE id = ?
        """, (complaint_id,)).fetchone()

        if not complaint:
            raise ValueError("Complaint not found.")

        if complaint["assigned_officer_id"] != officer_id:
            raise PermissionError(
                "This complaint is not assigned to you."
            )

        if (
            complaint["assigned_authority"]
            != officer["authority_type"]
        ):
            raise PermissionError(
                "Authority mismatch."
            )

        if (
            complaint["assigned_department"]
            != officer["department"]
        ):
            raise PermissionError(
                "Department mismatch."
            )

        if (
            complaint["assigned_jurisdiction"]
            != officer["jurisdiction"]
        ):
            raise PermissionError(
                "Jurisdiction mismatch."
            )

        if complaint["status"] in [
            "Resolved",
            "Rejected"
        ]:
            raise ValueError(
                "This complaint is already closed."
            )

        connection.execute("""
            INSERT INTO resolution_evidence (
                complaint_id,
                officer_id,
                image_path,
                comparison_results,
                review_status
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            complaint_id,
            officer_id,
            str(image_path),
            comparison_results,
            "Awaiting Citizen Confirmation"
        ))

        connection.execute("""
            UPDATE complaints
            SET status = ?,
                resolution_submitted_at = CURRENT_TIMESTAMP,
                resolved_at = NULL
            WHERE id = ?
        """, (
            "Awaiting Citizen Confirmation",
            complaint_id
        ))

    return True


# ============================================================
# 30. CITIZEN RESOLUTION CONFIRMATION
# ============================================================

def confirm_complaint_resolution(
    complaint_id,
    user_id,
    is_resolved,
    reason=None
):

    if not isinstance(is_resolved, bool):
        raise ValueError("Invalid confirmation.")

    if not is_resolved and (
        not reason or not reason.strip()
    ):
        raise ValueError(
            "Please explain why the issue is not resolved."
        )

    with get_connection() as connection:

        complaint = connection.execute("""
            SELECT *
            FROM complaints
            WHERE id = ?
            AND user_id = ?
        """, (
            complaint_id,
            user_id
        )).fetchone()

        if not complaint:
            raise PermissionError(
                "You cannot confirm this complaint."
            )

        if complaint["status"] != "Awaiting Citizen Confirmation":
            raise ValueError(
                "Complaint is not awaiting confirmation."
            )

        connection.execute("""
            INSERT INTO resolution_confirmations (
                complaint_id,
                user_id,
                is_resolved,
                reason
            )
            VALUES (?, ?, ?, ?)
        """, (
            complaint_id,
            user_id,
            1 if is_resolved else 0,
            reason.strip() if reason else None
        ))

        if is_resolved:

            connection.execute("""
                UPDATE complaints
                SET status = 'Resolved',
                    resolved_at = CURRENT_TIMESTAMP,
                    citizen_confirmed_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (complaint_id,))

            connection.execute("""
                UPDATE resolution_evidence
                SET review_status = 'Citizen Confirmed'
                WHERE id = (
                    SELECT MAX(id)
                    FROM resolution_evidence
                    WHERE complaint_id = ?
                )
            """, (complaint_id,))

        else:

            connection.execute("""
                UPDATE complaints
                SET status = 'In Progress',
                    resolution_failure_count =
                        resolution_failure_count + 1,
                    resolution_submitted_at = NULL,
                    citizen_confirmed_at = NULL
                WHERE id = ?
            """, (complaint_id,))

            connection.execute("""
                UPDATE resolution_evidence
                SET review_status = 'Citizen Rejected'
                WHERE id = (
                    SELECT MAX(id)
                    FROM resolution_evidence
                    WHERE complaint_id = ?
                )
            """, (complaint_id,))

            connection.execute("""
                INSERT INTO followups (
                    complaint_id,
                    message
                )
                VALUES (?, ?)
            """, (
                complaint_id,
                reason.strip()
            ))

    if not is_resolved:
        calculate_priority_score(complaint_id)

    return True


# ============================================================
# 31. GET RESOLUTION EVIDENCE
# ============================================================

def get_resolution_evidence(complaint_id):

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM resolution_evidence
            WHERE complaint_id = ?
            ORDER BY id DESC
        """, (complaint_id,)).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# 32. GET FOLLOW-UP EVIDENCE
# ============================================================

def get_followup_evidence(complaint_id):

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM followup_evidence
            WHERE complaint_id = ?
            ORDER BY id DESC
        """, (complaint_id,)).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# 33. SAVE FOLLOW-UP EVIDENCE
# ============================================================

def save_followup_evidence(
    complaint_id,
    image_path,
    comparison_results=None
):

    if not Path(image_path).is_file():
        raise ValueError("Image not found.")

    if isinstance(comparison_results, (dict, list)):
        comparison_results = json.dumps(
            comparison_results
        )

    with get_connection() as connection:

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
            str(image_path),
            comparison_results,
            "Pending"
        ))

        return cursor.lastrowid


# ============================================================
# 34. OFFICER DASHBOARD STATISTICS
# ============================================================

def get_officer_dashboard_stats(officer_id):

    complaints = get_officer_complaints(
        officer_id
    )

    stats = {
        "total": len(complaints),
        "Pending": 0,
        "In Progress": 0,
        "Awaiting Citizen Confirmation": 0,
        "Resolved": 0,
        "Rejected": 0
    }

    for complaint in complaints:

        status = complaint["status"]

        if status in stats:
            stats[status] += 1

    return stats


# ============================================================
# 35. ADMIN DASHBOARD STATISTICS
# ============================================================

def get_dashboard_stats():

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT status, COUNT(*) AS total
            FROM complaints
            GROUP BY status
        """).fetchall()

        stats = {
            "total": 0,
            "Pending": 0,
            "In Progress": 0,
            "Awaiting Citizen Confirmation": 0,
            "Resolved": 0,
            "Rejected": 0
        }

        for row in rows:

            if row["status"] in stats:
                stats[row["status"]] = row["total"]

            stats["total"] += row["total"]

        stats["public"] = connection.execute("""
            SELECT COUNT(*)
            FROM complaints
            WHERE visibility = 'Public'
        """).fetchone()[0]

        stats["private"] = connection.execute("""
            SELECT COUNT(*)
            FROM complaints
            WHERE visibility = 'Private'
        """).fetchone()[0]

        stats["unassigned"] = connection.execute("""
            SELECT COUNT(*)
            FROM complaints
            WHERE assigned_officer_id IS NULL
            AND status NOT IN ('Resolved', 'Rejected')
        """).fetchone()[0]

        return stats


# ============================================================
# 36. GET PRIORITY HISTORY
# ============================================================

def get_priority_history(complaint_id):

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM priority_history
            WHERE complaint_id = ?
            ORDER BY id DESC
        """, (complaint_id,)).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# 37. GET ALL COMMENTS
# ============================================================

def get_all_comments():

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT
                cm.*,
                u.name AS citizen_name
            FROM comments cm
            JOIN users u
                ON cm.user_id = u.id
            ORDER BY cm.id DESC
        """).fetchall()

        return [dict(row) for row in rows]


# ============================================================
# 38. BACKWARD COMPATIBILITY
# ============================================================

init_db = initialize_database


# ============================================================
# 39. MAIN EXECUTION
# ============================================================

if __name__ == "__main__":

    initialize_database()

    print("------------------------------------")
    print("CIVICTRUST AI DATABASE")
    print("------------------------------------")

    print("Citizen authentication: Ready")
    print("Officer authentication: Ready")
    print("Complaint management: Ready")
    print("Automatic officer assignment: Ready")
    print("Department routing: Ready")
    print("Jurisdiction filtering: Ready")
    print("Community feed: Ready")
    print("Community support: Ready")
    print("Community comments: Ready")
    print("Priority calculation: Ready")
    print("Resolution evidence: Ready")
    print("Citizen confirmation: Ready")

    print("------------------------------------")
    print("Database initialization completed.")
    print("------------------------------------")
def get_evidence_for_complaint(complaint_id):
    return {
        "resolution_evidence": get_resolution_evidence(complaint_id),
        "followup_evidence": get_followup_evidence(complaint_id)
    }
    # ============================================================
# GET OFFICER PROFILE BY ID
# ============================================================

def get_officer_by_id(officer_id):

    with get_connection() as connection:

        officer = connection.execute("""
            SELECT
                id,
                name,
                email,
                authority_type,
                department,
                designation,
                jurisdiction,
                active,
                created_at
            FROM officers
            WHERE id = ?
        """, (officer_id,)).fetchone()

        return dict(officer) if officer else None


def save_image_authenticity(
    complaint_ref,
    image_role,
    image_path,
    result
):

    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS image_authenticity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_ref TEXT NOT NULL,
                image_role TEXT NOT NULL,
                image_path TEXT NOT NULL,
                verdict TEXT,
                confidence REAL,
                needs_manual_review INTEGER,
                analysis_result TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            INSERT INTO image_authenticity (
                complaint_ref,
                image_role,
                image_path,
                verdict,
                confidence,
                needs_manual_review,
                analysis_result
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            str(complaint_ref),
            image_role,
            str(image_path),
            result.get("verdict"),
            result.get("confidence"),
            int(result.get("needs_manual_review", True)),
            json.dumps(result, default=str)
        ))