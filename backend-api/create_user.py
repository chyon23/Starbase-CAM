"""
create_user.py – add or reset a dashboard login.

  python create_user.py <username> --role admin|hr

Prompts for the password. Re-running for an existing username resets its
password and role and re-activates it.
"""
import argparse
import getpass

from auth import ROLES, hash_password
from database import ensure_users_table, get_conn

parser = argparse.ArgumentParser()
parser.add_argument("username")
parser.add_argument("--role", choices=ROLES, required=True)
args = parser.parse_args()

pw = getpass.getpass("Password: ")
if len(pw) < 10:
    raise SystemExit("Password must be at least 10 characters.")
if pw != getpass.getpass("Repeat password: "):
    raise SystemExit("Passwords do not match.")

ensure_users_table()
conn = get_conn()
with conn.cursor() as cur:
    cur.execute(
        """
        INSERT INTO dashboard_users (username, password_hash, role)
        VALUES (%s, %s, %s)
        ON CONFLICT (username) DO UPDATE
          SET password_hash = EXCLUDED.password_hash, role = EXCLUDED.role, is_active = TRUE
        """,
        (args.username.strip(), hash_password(pw), args.role),
    )
conn.commit()
conn.close()
print(f"User '{args.username}' saved with role '{args.role}'.")
