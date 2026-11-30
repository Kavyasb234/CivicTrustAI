import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent / "civictrust.db"

con = sqlite3.connect(DB)

# Configure Kavya as BBMP Sanitation Officer for Kengeri
con.execute(
    """
    UPDATE officers
    SET authority_type = ?,
        department = ?,
        designation = ?,
        jurisdiction = ?,
        active = 1
    WHERE id = ?
    """,
    (
        "BBMP",
        "Sanitation Department",
        "Sanitation Officer",
        "Kengeri",
        1
    )
)

# Assign existing Kengeri garbage complaints
con.execute(
    """
    UPDATE complaints
    SET assigned_authority = ?,
        assigned_department = ?,
        assigned_jurisdiction = ?,
        assigned_officer_id = ?
    WHERE LOWER(category) = 'garbage'
    AND LOWER(location) LIKE '%kengeri%'
    """,
    (
        "BBMP",
        "Sanitation Department",
        "Kengeri",
        1
    )
)

con.commit()

print("Officer configured:")
print(
    con.execute(
        """
        SELECT id, name, department, jurisdiction
        FROM officers WHERE id = 1
        """
    ).fetchall()
)

print("Assigned complaints:")
print(
    con.execute(
        """
        SELECT id, category, location, status
        FROM complaints
        WHERE assigned_officer_id = 1
        """
    ).fetchall()
)

con.close()