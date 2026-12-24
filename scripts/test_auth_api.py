r"""
test_auth_api.py – login / role / cookie checks against the local DB.
Run from project root:  .venv\Scripts\python.exe scripts\test_auth_api.py
Creates and removes temporary zz_* users; does not load the face models.
"""
import os, sys
BACKEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend-api")
sys.path.insert(0, BACKEND); os.chdir(BACKEND)
from fastapi.testclient import TestClient
from auth import hash_password
from database import ensure_schema, get_conn
import main

ensure_schema()
conn = get_conn(); cur = conn.cursor()
for u, r in (("zz_test_admin", "admin"), ("zz_test_hr", "hr")):
    cur.execute("INSERT INTO dashboard_users (username,password_hash,role) VALUES (%s,%s,%s) ON CONFLICT (username) DO UPDATE SET password_hash=EXCLUDED.password_hash", (u, hash_password("correct-horse"), r))
conn.commit()
try:
    c = TestClient(main.app)  # no `with` -> lifespan (model loading) skipped
    assert c.get("/api/employees").status_code == 401
    assert c.get("/snapshots/x.jpg").status_code == 401
    assert c.get("/enrolled-photos/x.jpg").status_code == 401
    assert c.post("/api/auth/login", json={"username": "zz_test_hr", "password": "nope"}).status_code == 401
    r = c.post("/api/auth/login", json={"username": "ZZ_test_hr", "password": "correct-horse"})
    assert r.status_code == 200 and r.json()["role"] == "hr", r.text
    assert "httponly" in r.headers["set-cookie"].lower()
    assert c.get("/api/auth/me").json() == {"username": "zz_test_hr", "role": "hr"}
    r = c.get("/api/employees"); assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert c.post("/api/employees/999999/deactivate").status_code == 403
    assert c.post("/api/enroll").status_code == 403
    c.post("/api/auth/logout"); c.cookies.clear()
    assert c.get("/api/employees").status_code == 401
    c.post("/api/auth/login", json={"username": "zz_test_admin", "password": "correct-horse"})
    assert c.post("/api/employees/999999/deactivate").status_code == 404
    cur.execute("UPDATE dashboard_users SET role='hr' WHERE username='zz_test_admin'"); conn.commit()
    assert c.get("/api/employees").status_code == 401, "role change must end the old session"
    cur.execute("UPDATE dashboard_users SET role='admin', is_active=FALSE WHERE username='zz_test_admin'"); conn.commit()
    assert c.get("/api/employees").status_code == 401, "deactivated user kept access"
    cur.execute("DELETE FROM dashboard_users WHERE username='zz_test_admin'"); conn.commit()
    assert c.get("/api/employees").status_code == 401, "deleted user kept access"
    c.cookies.clear(); c.cookies.set("sb_session", "forged.abc")
    assert c.get("/api/employees").status_code == 401
    c2 = TestClient(main.app)
    codes = [c2.post("/api/auth/login", json={"username": "zz_brute", "password": "x"}).status_code for _ in range(6)]
    assert codes == [401]*5 + [429], codes
    print("API auth tests OK")
finally:
    cur.execute("DELETE FROM dashboard_users WHERE username LIKE 'zz\\_%%'"); conn.commit(); conn.close()
