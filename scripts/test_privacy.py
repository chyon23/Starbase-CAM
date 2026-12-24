r"""
test_privacy.py – consent, ERP-code validation, employee deactivation and retention cleanup.
Run from project root:  .venv\Scripts\python.exe scripts\test_privacy.py
Uses only temporary zz_* rows/files (dated 400 days ago, cleanup run with 365 days),
so real data is never touched. Does not load the face models.
"""
import os
import shutil
import sys
import time

BACKEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend-api")
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)

from fastapi.testclient import TestClient  # noqa: E402

import cleanup  # noqa: E402
import main  # noqa: E402
from auth import hash_password  # noqa: E402
from database import ensure_schema, get_conn  # noqa: E402

FD = main.FLAGGED_DIR
ensure_schema()
conn = get_conn()
cur = conn.cursor()


def touch(name, old=False):
    p = FD / name
    p.write_bytes(b"x")
    if old:
        t = time.time() - 400 * 86400
        os.utime(p, (t, t))
    return p


try:
    cur.execute("SELECT 1 FROM information_schema.columns WHERE table_name='employees' AND column_name='consent_at'")
    assert cur.fetchone(), "consent_at column missing"

    cur.execute("INSERT INTO dashboard_users (username,password_hash,role) VALUES ('zz_admin',%s,'admin') "
                "ON CONFLICT (username) DO UPDATE SET password_hash=EXCLUDED.password_hash", (hash_password("pw-123456789"),))
    conn.commit()
    c = TestClient(main.app)
    c.post("/api/auth/login", json={"username": "zz_admin", "password": "pw-123456789"})
    files = [("photos", (f"{i}.jpg", b"x", "image/jpeg")) for i in range(3)]
    base = {"erp_emp_code": "zz1", "full_name": "T", "branch_name": "Skyfall"}
    r = c.post("/api/enroll", data=base, files=files)
    assert r.status_code == 422 and "consent" in r.text, r.text
    r = c.post("/api/enroll", data={**base, "erp_emp_code": "../../evil", "consent": "true"}, files=files)
    assert r.status_code == 422 and "ERP code" in r.text, r.text

    # --- deactivation erases face data but keeps the employee row and attendance ---
    cur.execute("INSERT INTO employees (erp_emp_code, full_name, branch_name) VALUES ('zz_del','Zed','Skyfall') RETURNING id")
    emp = cur.fetchone()[0]
    crop = touch("zz_crop.jpg")
    cur.execute("INSERT INTO flagged_reviews (suggested_employee_id,camera_id,confidence,snapshot_path) "
                "VALUES (%s,'zz',0.5,%s)", (emp, r"C:\Games\Starbase CAM\data\flagged_captures\zz_crop.jpg"))
    cur.execute("INSERT INTO activity_events (camera_id,employee_id,detected_name,activity_label,snapshot_path) "
                "VALUES ('zz',%s,'Zed','working','zz_act_keep.jpg') RETURNING id", (emp,))
    act = cur.fetchone()[0]
    cur.execute("INSERT INTO attendance_events (employee_id,camera_id,confidence) VALUES (%s,'zz',0.9)", (emp,))
    cur.execute("INSERT INTO face_embeddings (employee_id,embedding,angle_tag) VALUES (%s,%s::vector,'a')",
                (emp, str([1.0] + [0.0] * 511)))
    photo_dir = main.ENROLLED_DIR / "zz_del"
    photo_dir.mkdir(exist_ok=True)
    (photo_dir / "01_angle_1.jpg").write_bytes(b"x")
    conn.commit()

    r = c.post(f"/api/employees/{emp}/deactivate")  # the review is still pending
    assert r.status_code == 409 and "pending" in r.text, r.text
    assert crop.exists() and photo_dir.exists(), "refused deactivation must not erase anything"
    cur.execute("UPDATE flagged_reviews SET status='rejected' WHERE camera_id='zz'")
    conn.commit()

    assert c.post(f"/api/employees/{emp}/deactivate").status_code == 200
    assert not photo_dir.exists(), "enrolled photos not deleted"
    cur.execute("SELECT is_active, (SELECT count(*) FROM face_embeddings WHERE employee_id=e.id), "
                "(SELECT count(*) FROM attendance_events WHERE employee_id=e.id) FROM employees e WHERE id=%s", (emp,))
    assert cur.fetchone() == (False, 0, 1)
    assert [e["is_active"] for e in c.get("/api/employees").json() if e["id"] == emp] == [False]
    assert "zz_del" in c.get("/api/attendance/today").text, "history hidden after deactivation"
    assert not crop.exists(), "review crop not deleted"
    cur.execute("SELECT count(*) FROM flagged_reviews WHERE camera_id='zz'")
    assert cur.fetchone()[0] == 0
    cur.execute("SELECT detected_name, employee_id FROM activity_events WHERE id=%s", (act,))
    assert cur.fetchone() == ("Former employee", None)
    cur.execute("DELETE FROM activity_events WHERE id=%s", (act,))
    conn.commit()

    # --- retention cleanup ---
    old = "NOW() - interval '400 days'"
    cur.execute(f"INSERT INTO flagged_reviews (camera_id,confidence,snapshot_path,status,captured_at) VALUES "
                f"('zz',0.5,'zz_old_resolved.jpg','rejected',{old}), ('zz',0.5,'zz_old_pending.jpg','pending',{old}), "
                f"('zz',0.5,'zz_new_resolved.jpg','approved',NOW())")
    cur.execute(f"INSERT INTO activity_events (camera_id,activity_label,snapshot_path,event_time) VALUES "
                f"('zz','x','zz_old_act.jpg',{old}), ('zz','x','zz_new_act.jpg',NOW())")
    conn.commit()
    f = {n: touch(f"{n}.jpg", old=True) for n in
         ("zz_old_resolved", "zz_old_pending", "zz_new_resolved", "zz_old_act", "zz_new_act", "zz_orphan_old")}
    f["zz_orphan_new"] = touch("zz_orphan_new.jpg")

    s = cleanup.run(dry_run=True, days=365)
    assert s["reviews"] >= 1 and s["activity_events"] >= 1
    assert all(p.exists() for p in f.values()), "dry run deleted files"

    cleanup.run(dry_run=False, days=365)
    gone = {"zz_old_resolved", "zz_old_act", "zz_orphan_old"}
    for n, p in f.items():
        assert p.exists() == (n not in gone), f"{n}: exists={p.exists()}"
    cur.execute("SELECT snapshot_path FROM flagged_reviews WHERE camera_id='zz' ORDER BY 1")
    assert [r[0] for r in cur.fetchall()] == ["zz_new_resolved.jpg", "zz_old_pending.jpg"]
    cur.execute("SELECT snapshot_path FROM activity_events WHERE camera_id='zz'")
    assert [r[0] for r in cur.fetchall()] == ["zz_new_act.jpg"]
    print("privacy tests OK")
finally:
    conn.rollback()
    cur.execute("DELETE FROM flagged_reviews WHERE camera_id='zz'")
    cur.execute("DELETE FROM activity_events WHERE camera_id='zz'")
    cur.execute("DELETE FROM employees WHERE erp_emp_code LIKE 'zz%%'")
    cur.execute("DELETE FROM dashboard_users WHERE username='zz_admin'")
    conn.commit()
    conn.close()
    for p in FD.glob("zz_*"):
        p.unlink()
    shutil.rmtree(main.ENROLLED_DIR / "zz_del", ignore_errors=True)
