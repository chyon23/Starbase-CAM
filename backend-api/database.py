"""
database.py – PostgreSQL connection helper with pgvector registered.
"""
from pathlib import Path, PureWindowsPath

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



def ensure_schema():
    """Apply database/init.sql (every statement is idempotent) so existing DBs get new tables/columns."""
    schema = (Path(__file__).resolve().parents[1] / "database" / "init.sql").read_text(encoding="utf-8")
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute(schema)
    conn.commit()
    conn.close()


def snapshot_name(path: str) -> str:
    """File name of a stored snapshot path. The worker on Windows stores D:\\...\\x.jpg, which
    pathlib on Linux (Docker) would not split; PureWindowsPath splits on both \\ and /."""
    return PureWindowsPath(path).name
