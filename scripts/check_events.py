import psycopg2
from pgvector.psycopg2 import register_vector

conn = psycopg2.connect(
    dbname="attendance_db", user="starbase", password="starbase_dev_password", host="localhost", port=5432
)
cur = conn.cursor()

cur.execute("""
    SELECT ae.id, e.erp_emp_code, e.full_name, ae.camera_id, ae.confidence, ae.event_time
    FROM attendance_events ae
    JOIN employees e ON e.id = ae.employee_id
    ORDER BY ae.id DESC LIMIT 5
""")
print("Attendance Events:")
for r in cur.fetchall():
    print(" ", r)

cur.execute("""
    SELECT fr.id, e.erp_emp_code, e.full_name, fr.confidence, fr.status, fr.captured_at
    FROM flagged_reviews fr
    LEFT JOIN employees e ON e.id = fr.suggested_employee_id
    ORDER BY fr.id DESC LIMIT 5
""")
print("\nFlagged Reviews:")
for r in cur.fetchall():
    print(" ", r)
