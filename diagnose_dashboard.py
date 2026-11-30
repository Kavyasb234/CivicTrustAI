"""Read-only CivicTrust AI diagnostics. Does not modify the database."""
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent / 'civictrust.db'
if not DB.exists():
    raise SystemExit(f'Database not found at: {DB}\nPut this script in the same folder as civictrust.db.')

con = sqlite3.connect(f'file:{DB.as_posix()}?mode=ro', uri=True)
con.row_factory = sqlite3.Row

def rows(sql):
    try:
        return [dict(r) for r in con.execute(sql).fetchall()]
    except Exception as e:
        return [{'diagnostic_error': str(e)}]

print('\n=== DATABASE FILE ===')
print(DB)
print('\n=== OFFICERS (passwords intentionally excluded) ===')
for r in rows("SELECT id,name,email,authority_type,department,designation,jurisdiction,active FROM officers ORDER BY id"):
    print(r)
print('\n=== COMPLAINT COUNTS ===')
for r in rows("SELECT COUNT(*) AS total FROM complaints"):
    print(r)
print('\n=== COMPLAINT ROUTING SUMMARY ===')
for r in rows("SELECT category,assigned_authority,assigned_department,assigned_jurisdiction,assigned_officer_id,status,COUNT(*) AS total FROM complaints GROUP BY category,assigned_authority,assigned_department,assigned_jurisdiction,assigned_officer_id,status ORDER BY total DESC"):
    print(r)
print('\n=== LATEST 10 COMPLAINTS (descriptions and private coordinates excluded) ===')
for r in rows("SELECT id,public_id,category,location,assigned_authority,assigned_department,assigned_jurisdiction,assigned_officer_id,status FROM complaints ORDER BY id DESC LIMIT 10"):
    print(r)
con.close()
print('\nRead-only check complete. No database rows were changed.')
