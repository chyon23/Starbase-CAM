import psycopg2
from pgvector.psycopg2 import register_vector

try:
    conn = psycopg2.connect(
        host='localhost', port=5432,
        dbname='attendance_db', user='starbase', password='starbase_dev_password'
    )
    conn.autocommit = True
    register_vector(conn)
    cur = conn.cursor()
    cur.execute('SELECT COUNT(*) FROM employees')
    print('Employees:', cur.fetchone()[0])
    cur.execute('SELECT COUNT(*) FROM face_embeddings')
    print('Embeddings:', cur.fetchone()[0])
    cur.execute('SELECT id, emp_code, full_name FROM employees')
    rows = cur.fetchall()
    for r in rows:
        print(f'  EMP id={r[0]} code={r[1]} name={r[2]}')
    print('DB connection: OK')
except Exception as e:
    print('DB ERROR:', e)
