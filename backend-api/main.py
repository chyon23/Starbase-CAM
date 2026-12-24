"""
main.py – FastAPI backend for Starbase Vision Attendance.

Endpoints:
  GET  /healthz                      – DB + model health check
  POST /api/enroll                   – Enroll an employee with 3‑6 face photos
  GET  /api/employees                – List all enrolled employees + embedding counts
  GET  /api/attendance/today         – Today's daily_attendance_summary
  GET  /api/reviews/pending          – Pending flagged reviews
  POST /api/reviews/{id}/resolve     – Approve or reject a flagged review
  Static: /snapshots/*               – Serve data/flagged_captures/
  POST /api/auth/login | /logout, GET /api/auth/me – dashboard session (cookie)

All routes except /healthz and login/logout require a session; enroll and
employee deactivation require role=admin.
"""

import csv
import io
import logging
import re
import shutil
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Literal, Optional

import cv2
import numpy as np
import psycopg2
import time

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from insightface.app import FaceAnalysis
from pydantic import BaseModel

from auth import COOKIE_NAME, TOKEN_TTL_SECONDS, make_token, read_token, verify_password
from config import COOKIE_SECURE, INFERENCE_DEVICE
from database import ensure_schema, get_conn, snapshot_name

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENROLLED_DIR = PROJECT_ROOT / "data" / "enrolled_photos"
FLAGGED_DIR = PROJECT_ROOT / "data" / "flagged_captures"
ENROLLED_DIR.mkdir(parents=True, exist_ok=True)
FLAGGED_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# ---------------------------------------------------------------------------
# InsightFace singleton (shared with vision-worker so embeddings are compatible)
# ---------------------------------------------------------------------------
_face_app: FaceAnalysis | None = None


def _load_face_app() -> FaceAnalysis:
    if INFERENCE_DEVICE == "cuda":
        model_name = "buffalo_l"
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        ctx_id = 0
        det_size = (640, 640)
    else:  # cpu
        model_name = "buffalo_sc"
        providers = ["CPUExecutionProvider"]
        ctx_id = -1
        det_size = (320, 320)
    logging.info(f"Loading InsightFace model '{model_name}' on '{INFERENCE_DEVICE}'")
    app = FaceAnalysis(name=model_name, providers=providers, ctx_id=ctx_id, det_size=det_size)
    app.prepare(ctx_id=ctx_id)
    logging.info("InsightFace model ready.")
    return app


def get_face_app() -> FaceAnalysis:
    global _face_app
    if _face_app is None:
        raise HTTPException(status_code=503, detail="Face engine not ready")
    return _face_app


# ---------------------------------------------------------------------------
# CLIP Singleton for semantic search
# ---------------------------------------------------------------------------
_search_clip = None

def _get_search_clip():
    global _search_clip
    if _search_clip is None:
        import warnings, os as _os
        _os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from sentence_transformers import SentenceTransformer
        logging.info("Loading CLIP for search API…")
        _search_clip = SentenceTransformer("clip-ViT-B-32")
        logging.info("CLIP search model ready.")
    return _search_clip


# ---------------------------------------------------------------------------
# Lifespan (startup / shutdown)
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    global _face_app, _search_clip
    ensure_schema()
    _face_app = _load_face_app()
    _search_clip = _get_search_clip()
    yield
    _face_app = None
    _search_clip = None
    logging.info("Engines unloaded.")


# ---------------------------------------------------------------------------
# App + CORS
# ---------------------------------------------------------------------------
app = FastAPI(title="Starbase Vision Attendance API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Auth – every /api, /snapshots and /enrolled-photos request needs a session
# ---------------------------------------------------------------------------
PUBLIC_PATHS = {"/healthz", "/api/auth/login", "/api/auth/logout"}


def _is_admin_only(method: str, path: str) -> bool:
    return method == "POST" and (path == "/api/enroll" or path.startswith("/api/employees/"))


def _session_user_valid(user: dict) -> bool:
    """A signed cookie stays valid for 12h, so also require the account to still exist, be active
    and have the same role; otherwise a removed user keeps access until the cookie expires."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM dashboard_users WHERE id = %s AND is_active = TRUE AND role = %s",
                (user["uid"], user["role"]),
            )
            return cur.fetchone() is not None
    finally:
        conn.close()


@app.middleware("http")
async def require_login(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or path in PUBLIC_PATHS:
        return await call_next(request)
    user = read_token(request.cookies.get(COOKIE_NAME))
    if user is None or not await run_in_threadpool(_session_user_valid, user):
        return JSONResponse({"detail": "Not logged in"}, status_code=401)
    if _is_admin_only(request.method, path) and user["role"] != "admin":
        return JSONResponse({"detail": "Admin only"}, status_code=403)
    request.state.user = user
    response = await call_next(request)
    # Face photos / personal data must not linger in a shared PC's browser cache after logout
    response.headers["Cache-Control"] = "no-store"
    return response


# shortcut: in-memory, per-process login throttle; move to Redis if the API runs multiple workers
_failed_logins: dict[str, list[float]] = {}
MAX_FAILS, LOCK_SECONDS = 5, 300


class LoginBody(BaseModel):
    username: str
    password: str


@app.post("/api/auth/login")
def login(body: LoginBody):
    key = body.username.strip().lower()
    now = time.time()
    recent = [t for t in _failed_logins.get(key, []) if now - t < LOCK_SECONDS]
    if len(recent) >= MAX_FAILS:
        raise HTTPException(status_code=429, detail="Too many attempts, try again in 5 minutes")

    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, username, password_hash, role FROM dashboard_users "
            "WHERE lower(username) = %s AND is_active = TRUE",
            (key,),
        )
        row = cur.fetchone()
    conn.close()

    if row is None or not verify_password(body.password, row[2]):
        _failed_logins[key] = recent + [now]
        raise HTTPException(status_code=401, detail="Wrong username or password")

    _failed_logins.pop(key, None)
    resp = JSONResponse({"username": row[1], "role": row[3]})
    resp.set_cookie(
        COOKIE_NAME, make_token(row[0], row[1], row[3]),
        max_age=TOKEN_TTL_SECONDS, httponly=True, samesite="strict", secure=COOKIE_SECURE,
    )
    return resp


@app.post("/api/auth/logout")
def logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE_NAME)
    return resp


@app.get("/api/auth/me")
def me(request: Request):
    u = request.state.user
    return {"username": u["usr"], "role": u["role"]}


# Static files for flagged captures and enrolled photos
app.mount("/snapshots", StaticFiles(directory=str(FLAGGED_DIR)), name="snapshots")
app.mount("/enrolled-photos", StaticFiles(directory=str(ENROLLED_DIR)), name="enrolled-photos")


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------
def _decode_image(data: bytes) -> np.ndarray:
    """Decode JPEG/PNG bytes to a BGR numpy array."""
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image")
    return img


def _delete_capture(path: str) -> None:
    """Delete a snapshot by file name from data/flagged_captures (stored paths may predate a folder move)."""
    (FLAGGED_DIR / snapshot_name(path)).unlink(missing_ok=True)


def _l2_norm(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/healthz")
def healthz():
    """Return 200 if DB is reachable and face model is loaded."""
    db_ok = False
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        db_ok = True
    except Exception as exc:
        logging.error(f"DB health check failed: {exc}")

    model_ok = _face_app is not None
    if not db_ok or not model_ok:
        raise HTTPException(status_code=503, detail={
            "db": db_ok, "model": model_ok
        })
    return {"status": "ok", "db": True, "model": True, "inference_device": INFERENCE_DEVICE}


ERP_CODE_RE = re.compile(r"[A-Za-z0-9_\- ]{1,50}")


@app.post("/api/enroll")
async def enroll(
    erp_emp_code: str = Form(...),
    full_name: str = Form(...),
    branch_name: str = Form(...),
    consent: bool = Form(False),
    photos: list[UploadFile] = File(...),
):
    """Enroll an employee with 3–6 face photos."""
    if not consent:
        raise HTTPException(status_code=422, detail="Employee consent is required before storing face data.")
    # The code becomes a folder name under data/enrolled_photos – block path traversal
    if not ERP_CODE_RE.fullmatch(erp_emp_code):
        raise HTTPException(status_code=422, detail="ERP code may only contain letters, digits, space, - and _ (max 50).")
    if not (3 <= len(photos) <= 6):
        raise HTTPException(status_code=422, detail="Provide between 3 and 6 photos.")

    face_app = get_face_app()
    embeddings: list[tuple[np.ndarray, str]] = []  # (embedding, angle_tag)
    photo_dir = ENROLLED_DIR / erp_emp_code
    photo_dir.mkdir(parents=True, exist_ok=True)

    for idx, upload in enumerate(photos):
        raw = await upload.read()
        try:
            img = _decode_image(raw)
        except ValueError:
            raise HTTPException(status_code=422, detail=f"Photo {idx + 1} could not be decoded.")
        rgb = img[:, :, ::-1]
        faces = face_app.get(rgb)
        if len(faces) != 1:
            raise HTTPException(
                status_code=422,
                detail=f"Photo {idx + 1} must contain exactly 1 face (found {len(faces)}).",
            )
        # Save raw JPEG for future re-indexing
        dest = photo_dir / f"{idx + 1:02d}_angle_{idx + 1}.jpg"
        dest.write_bytes(raw)

        emb = _l2_norm(faces[0].embedding.astype(np.float32))
        angle_tag = f"angle_{idx + 1}"
        embeddings.append((emb, angle_tag))

    # Upsert employee + replace embeddings
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            # Upsert employee
            cur.execute(
                """
                INSERT INTO employees (erp_emp_code, full_name, branch_name, consent_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (erp_emp_code) DO UPDATE
                    SET full_name = EXCLUDED.full_name,
                        branch_name = EXCLUDED.branch_name,
                        consent_at = NOW(),
                        is_active = TRUE
                RETURNING id;
                """,
                (erp_emp_code, full_name, branch_name),
            )
            emp_id = cur.fetchone()[0]

            # Replace face embeddings
            cur.execute("DELETE FROM face_embeddings WHERE employee_id = %s;", (emp_id,))
            for emb, angle_tag in embeddings:
                cur.execute(
                    """
                    INSERT INTO face_embeddings (employee_id, embedding, angle_tag)
                    VALUES (%s, %s, %s);
                    """,
                    (emp_id, emb, angle_tag),
                )
        conn.commit()
        conn.close()
    except Exception as exc:
        logging.error(f"Enroll DB error: {exc}")
        raise HTTPException(status_code=500, detail="Database error during enrollment.")

    logging.info(f"Enrolled {erp_emp_code} ({full_name}) with {len(embeddings)} embeddings")
    return {
        "erp_emp_code": erp_emp_code,
        "full_name": full_name,
        "embeddings_stored": len(embeddings),
    }


@app.get("/api/employees")
def list_employees():
    """List all employees (active and inactive) with their embedding counts and photo previews."""
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT e.id, e.erp_emp_code, e.full_name, e.branch_name,
                       e.is_active, COUNT(fe.id) AS embedding_count, e.created_at
                FROM employees e
                LEFT JOIN face_embeddings fe ON fe.employee_id = e.id
                GROUP BY e.id
                ORDER BY e.full_name;
                """
            )
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
        conn.close()
    except Exception as exc:
        logging.error(f"list_employees error: {exc}")
        raise HTTPException(status_code=500, detail="Database error.")

    result = []
    for r in rows:
        item = dict(zip(cols, r))
        emp_code = item["erp_emp_code"]
        emp_dir = ENROLLED_DIR / emp_code
        photos = []
        if emp_dir.exists():
            photos = sorted([f.name for f in emp_dir.glob("*.jpg")])
        item["photo_url"] = f"/enrolled-photos/{emp_code}/{photos[0]}" if photos else None
        item["photo_count"] = len(photos)
        if item.get("created_at") and hasattr(item["created_at"], "isoformat"):
            item["created_at"] = item["created_at"].isoformat()
        result.append(item)
    return result


@app.post("/api/employees/{emp_id}/deactivate")
def deactivate_employee(emp_id: int):
    """Mark an employee inactive and erase their face data; the row and attendance history stay for payroll."""
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("SELECT erp_emp_code, full_name FROM employees WHERE id = %s", (emp_id,))
            row = cur.fetchone()
            if not row:
                conn.close()
                raise HTTPException(status_code=404, detail="Employee not found")
            erp_code, name = row[0], row[1]
            # A pending review may still become a punch, so HR must decide before its crop is erased
            cur.execute(
                "SELECT count(*) FROM flagged_reviews WHERE suggested_employee_id = %s AND status = 'pending'",
                (emp_id,),
            )
            pending = cur.fetchone()[0]
            if pending:
                conn.close()
                raise HTTPException(
                    status_code=409,
                    detail=f"{pending} pending review(s) for {name}. Resolve them in Flagged Reviews first.",
                )
            # Their flagged face crops are biometric data too: remove rows now, files after commit
            cur.execute(
                "DELETE FROM flagged_reviews WHERE suggested_employee_id = %s RETURNING snapshot_path",
                (emp_id,),
            )
            crop_paths = [r[0] for r in cur.fetchall()]
            cur.execute(
                "UPDATE activity_events SET detected_name = 'Former employee', employee_id = NULL WHERE employee_id = %s",
                (emp_id,),
            )
            cur.execute("DELETE FROM face_embeddings WHERE employee_id = %s", (emp_id,))
            cur.execute("UPDATE employees SET is_active = FALSE WHERE id = %s", (emp_id,))
        conn.commit()
        conn.close()

        for p in crop_paths:
            _delete_capture(p)

        # Delete photo folder
        emp_dir = ENROLLED_DIR / erp_code
        if emp_dir.exists():
            shutil.rmtree(emp_dir, ignore_errors=True)

        logging.info(f"Deactivated employee {erp_code} ({name})")
        return {"status": "ok", "deactivated_id": emp_id, "deactivated_name": name}
    except HTTPException:
        raise
    except Exception as exc:
        logging.error(f"deactivate_employee error: {exc}")
        raise HTTPException(status_code=500, detail="Database error.")


@app.get("/api/attendance/today")
def attendance_today():
    """Return today's attendance summary (Asia/Dhaka timezone)."""
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT erp_emp_code, full_name, branch_name, work_date,
                       first_in, last_out, total_detections
                FROM daily_attendance_summary
                WHERE work_date = (NOW() AT TIME ZONE 'Asia/Dhaka')::DATE
                ORDER BY first_in;
                """
            )
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
        conn.close()
    except Exception as exc:
        logging.error(f"attendance_today error: {exc}")
        raise HTTPException(status_code=500, detail="Database error.")

    result = []
    for r in rows:
        row = dict(zip(cols, r))
        # Serialize datetimes / dates to ISO strings for JSON
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                row[k] = v.isoformat()
        result.append(row)
    return result


@app.get("/api/reviews/pending")
def reviews_pending():
    """List pending flagged reviews joined with suggested employee info."""
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT fr.id, fr.suggested_employee_id, fr.camera_id, fr.confidence,
                       fr.snapshot_path, fr.status, fr.captured_at,
                       e.erp_emp_code, e.full_name, e.branch_name
                FROM flagged_reviews fr
                LEFT JOIN employees e ON e.id = fr.suggested_employee_id
                WHERE fr.status = 'pending'
                ORDER BY fr.captured_at DESC;
                """
            )
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
        conn.close()
    except Exception as exc:
        logging.error(f"reviews_pending error: {exc}")
        raise HTTPException(status_code=500, detail="Database error.")

    result = []
    for r in rows:
        row = dict(zip(cols, r))
        # Build a usable snapshot URL from the filename
        snap = snapshot_name(row["snapshot_path"]) if row["snapshot_path"] else None
        row["snapshot_url"] = f"/snapshots/{snap}" if snap else None
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                row[k] = v.isoformat()
        result.append(row)
    return result


@app.post("/api/reviews/{review_id}/resolve")
def resolve_review(review_id: int, payload: dict):
    """
    Resolve a flagged review.
    Body: {"action": "approve" | "reject"}
    """
    action: str = payload.get("action", "")
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=422, detail="action must be 'approve' or 'reject'.")

    try:
        conn = get_conn()
        with conn.cursor() as cur:
            # Fetch the review
            cur.execute(
                """
                SELECT id, suggested_employee_id, camera_id, confidence, captured_at, status
                FROM flagged_reviews
                WHERE id = %s;
                """,
                (review_id,),
            )
            row = cur.fetchone()
            if row is None:
                conn.close()
                raise HTTPException(status_code=404, detail="Review not found.")
            review = dict(zip([d[0] for d in cur.description], row))
            if review["status"] != "pending":
                conn.close()
                raise HTTPException(status_code=409, detail=f"Review is already '{review['status']}'.")

            if action == "approve":
                if review["suggested_employee_id"] is None:
                    conn.close()
                    raise HTTPException(status_code=422, detail="Cannot approve – no suggested employee.")
                # Insert a verified attendance event using the original capture timestamp
                cur.execute(
                    """
                    INSERT INTO attendance_events (employee_id, camera_id, confidence, event_time)
                    VALUES (%s, %s, %s, %s);
                    """,
                    (
                        review["suggested_employee_id"],
                        review["camera_id"],
                        review["confidence"],
                        review["captured_at"],
                    ),
                )
                cur.execute(
                    "UPDATE flagged_reviews SET status = 'approved' WHERE id = %s;",
                    (review_id,),
                )
            else:  # reject
                cur.execute(
                    "UPDATE flagged_reviews SET status = 'rejected' WHERE id = %s;",
                    (review_id,),
                )
        conn.commit()
        conn.close()
    except HTTPException:
        raise
    except Exception as exc:
        logging.error(f"resolve_review error: {exc}")
        raise HTTPException(status_code=500, detail="Database error.")

    return {"review_id": review_id, "action": action, "status": "ok"}


# ---------------------------------------------------------------------------
# Phase 2: AI Semantic Search Endpoints
# ---------------------------------------------------------------------------

OBJECT_SYNONYMS = {
    "phone": ["phone", "cell phone", "mobile"],
    "coffee": ["coffee", "cup", "bottle", "bowl"],
    "cup": ["cup", "mug"],
    "bottle": ["bottle"],
    "laptop": ["laptop", "computer"],
    "bag": ["backpack", "handbag", "bag"],
    "tie": ["tie"],
    "book": ["book"],
    "plant": ["potted plant", "plant"],
    "knife": ["knife"],
    "fork": ["fork"],
    "spoon": ["spoon"],
    "scissors": ["scissors"],
    "remote": ["remote"],
}

POSTURE_KEYWORDS = {
    "sitting": ["sitting", "seated"],
    "standing": ["standing", "stand"],
}


@app.get("/api/search/activity")
def search_activity(q: str, limit: int = 24):
    """
    Smart hybrid search over activity_events:
    Combines explicit object/action keyword filters with CLIP semantic vector ranking.
    Avoids returning irrelevant sitting persons when searching for a phone/coffee.
    """
    q_str = q.strip()
    if not q_str:
        raise HTTPException(status_code=422, detail="Query cannot be empty.")

    q_lower = q_str.lower()
    clip = _get_search_clip()

    # Encode query to normalized 512-dim vector
    text_emb = clip.encode(q_str, show_progress_bar=False).astype(float)
    norm = float(np.linalg.norm(text_emb))
    if norm > 0:
        text_emb = text_emb / norm

    # 1. Identify explicit object filters in query
    matched_object_terms = []
    for key, syns in OBJECT_SYNONYMS.items():
        if any(s in q_lower for s in syns):
            matched_object_terms.extend(syns)

    # 2. Identify posture filters in query
    matched_posture = None
    for posture, syns in POSTURE_KEYWORDS.items():
        if any(s in q_lower for s in syns):
            matched_posture = posture
            break

    try:
        conn = get_conn()
        with conn.cursor() as cur:
            # Build query dynamically
            conditions = ["1=1"]
            params = []

            # If user explicitly wants an object (e.g. phone, coffee, laptop)
            if matched_object_terms:
                obj_conds = []
                for term in set(matched_object_terms):
                    obj_conds.append("activity_label ILIKE %s")
                    params.append(f"%{term}%")
                    obj_conds.append("objects_detected::text ILIKE %s")
                    params.append(f"%{term}%")
                conditions.append(f"({' OR '.join(obj_conds)})")

            # If user explicitly asked for posture (e.g. sitting vs standing)
            if matched_posture:
                conditions.append("activity_label ILIKE %s")
                params.append(f"%{matched_posture}%")

            where_clause = " AND ".join(conditions)

            # Query with cosine similarity ranking
            sql = f"""
                SELECT id, camera_id, employee_id, detected_name, activity_label,
                       objects_detected, zone_name, confidence, snapshot_path, event_time,
                       (1 - (frame_embedding <=> %s))::float AS score
                FROM activity_events
                WHERE {where_clause}
                ORDER BY frame_embedding <=> %s
                LIMIT %s;
            """
            cur.execute(sql, [text_emb] + params + [text_emb, limit])
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]

            # If strict filter returned nothing, check if it was due to specific object requirement
            if not rows and matched_object_terms:
                conn.close()
                clean_term = matched_object_terms[0]
                return {
                    "query": q_str,
                    "count": 0,
                    "results": [],
                    "message": f"No activity events matching '{clean_term}' were found. (No one with a {clean_term} has been captured by the camera yet).",
                }

            # Fallback for open-ended queries (threshold gating: minimum score 0.22)
            if not rows and not matched_object_terms and not matched_posture:
                cur.execute(
                    """
                    SELECT id, camera_id, employee_id, detected_name, activity_label,
                           objects_detected, zone_name, confidence, snapshot_path, event_time,
                           (1 - (frame_embedding <=> %s))::float AS score
                    FROM activity_events
                    WHERE (1 - (frame_embedding <=> %s)) >= 0.22
                    ORDER BY frame_embedding <=> %s
                    LIMIT %s;
                    """,
                    (text_emb, text_emb, text_emb, limit),
                )
                rows = cur.fetchall()
                cols = [d[0] for d in cur.description]

        conn.close()
    except Exception as exc:
        logging.error(f"search_activity error: {exc}")
        raise HTTPException(status_code=500, detail="Database error.")

    result = []
    for r in rows:
        row = dict(zip(cols, r))
        snap = snapshot_name(row["snapshot_path"]) if row.get("snapshot_path") else None
        row["snapshot_url"] = f"/snapshots/{snap}" if snap else None
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                row[k] = v.isoformat()
        result.append(row)

    return {"query": q_str, "count": len(result), "results": result}


@app.get("/api/activity/live")
def activity_live(limit: int = 50):
    """
    Return most recent activity events (last 60 seconds).
    Used for the live 'who is where' panel.
    """
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, camera_id, employee_id, detected_name, activity_label,
                       objects_detected, zone_name, confidence, snapshot_path, event_time
                FROM activity_events
                WHERE event_time >= NOW() - INTERVAL '60 seconds'
                ORDER BY event_time DESC
                LIMIT %s;
                """,
                (limit,),
            )
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
        conn.close()
    except Exception as exc:
        logging.error(f"activity_live error: {exc}")
        raise HTTPException(status_code=500, detail="Database error.")

    result = []
    for r in rows:
        row = dict(zip(cols, r))
        snap = snapshot_name(row["snapshot_path"]) if row.get("snapshot_path") else None
        row["snapshot_url"] = f"/snapshots/{snap}" if snap else None
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                row[k] = v.isoformat()
        result.append(row)
    return result


# ---------------------------------------------------------------------------
# Reports: CSV / JSON export
# ---------------------------------------------------------------------------

@app.get("/api/report/attendance")
def report_attendance(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    branch: Optional[str] = None,
    fmt: str = "json",
):
    """
    Export attendance summary for a date range.
    GET /api/report/attendance?date_from=2026-11-01&date_to=2026-11-16&fmt=csv
    """
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            filters = ["1=1"]
            params = []
            if date_from:
                filters.append("work_date >= %s")
                params.append(date_from)
            if date_to:
                filters.append("work_date <= %s")
                params.append(date_to)
            if branch:
                filters.append("branch_name = %s")
                params.append(branch)
            where = " AND ".join(filters)
            cur.execute(
                f"""
                SELECT erp_emp_code, full_name, branch_name, work_date,
                       first_in, last_out, total_detections
                FROM daily_attendance_summary
                WHERE {where}
                ORDER BY work_date DESC, full_name;
                """,
                params,
            )
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
        conn.close()
    except Exception as exc:
        logging.error(f"report_attendance error: {exc}")
        raise HTTPException(status_code=500, detail="Database error.")

    # Serialize datetimes
    data = []
    for r in rows:
        row = dict(zip(cols, r))
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                row[k] = v.isoformat()
        data.append(row)

    if fmt == "csv":
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=cols)
        writer.writeheader()
        writer.writerows(data)
        output.seek(0)
        fname = f"attendance_{date_from or 'all'}_{date_to or 'all'}.csv"
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={fname}"},
        )
    return {"count": len(data), "rows": data}


@app.get("/api/report/activity")
def report_activity(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    employee_name: Optional[str] = None,
    zone: Optional[str] = None,
    fmt: str = "json",
):
    """
    Export activity events for a date range.
    GET /api/report/activity?date_from=2026-11-16&fmt=csv
    """
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            filters = ["1=1"]
            params = []
            if date_from:
                filters.append("event_time >= %s::timestamptz")
                params.append(date_from)
            if date_to:
                filters.append("event_time < (%s::date + INTERVAL '1 day')::timestamptz")
                params.append(date_to)
            if employee_name:
                filters.append("detected_name ILIKE %s")
                params.append(f"%{employee_name}%")
            if zone:
                filters.append("zone_name = %s")
                params.append(zone)
            where = " AND ".join(filters)
            cur.execute(
                f"""
                SELECT id, camera_id, detected_name, activity_label,
                       zone_name, confidence, event_time
                FROM activity_events
                WHERE {where}
                ORDER BY event_time DESC
                LIMIT 5000;
                """,
                params,
            )
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
        conn.close()
    except Exception as exc:
        logging.error(f"report_activity error: {exc}")
        raise HTTPException(status_code=500, detail="Database error.")

    data = []
    for r in rows:
        row = dict(zip(cols, r))
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                row[k] = v.isoformat()
        data.append(row)

    if fmt == "csv":
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=cols)
        writer.writeheader()
        writer.writerows(data)
        output.seek(0)
        fname = f"activity_{date_from or 'all'}_{date_to or 'all'}.csv"
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={fname}"},
        )
    return {"count": len(data), "rows": data}

