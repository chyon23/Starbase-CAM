"""
database.py – PostgreSQL connection helper with pgvector registered.
"""
from pathlib import Path

import psycopg2
from pgvector.psycopg2 import register_vector
from config import (
    POSTGRES_USER,
    POSTGRES_PASSWORD,
    POSTGRES_DB,
    POSTGRES_HOST,
    POSTGRES_PORT,
)


def get_conn():
    """Return a new psycopg2 connection with the vector type registered."""
    conn = psycopg2.connect(
        dbname=POSTGRES_DB,
        user=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
        host=POSTGRES_HOST,
        port=POSTGRES_PORT,
    )
    register_vector(conn)
    conn.commit()
    return conn



def ensure_users_table():
    """Create dashboard_users on DBs initialised before login existed."""
    schema = (Path(__file__).resolve().parents[1] / "database" / "init.sql").read_text(encoding="utf-8")
    start = schema.index("CREATE TABLE IF NOT EXISTS dashboard_users")
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute(schema[start:schema.index(");", start) + 2])
    conn.commit()
    conn.close()
