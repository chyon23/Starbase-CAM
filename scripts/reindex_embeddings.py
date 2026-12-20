#!/usr/bin/env python3
"""
scripts/reindex_embeddings.py
─────────────────────────────
GPU Migration Utility — re-computes 512-D face embeddings from the archived
raw JPEGs in data/enrolled_photos/ using whichever INFERENCE_DEVICE is set
in .env, then atomically replaces every row in face_embeddings.

Usage:
    # From the project root
    python scripts/reindex_embeddings.py

Exit codes:
    0  — success (even if some photos warned)
    1  — fatal error (DB unreachable, model load failed, etc.)
"""

import sys
import os
from pathlib import Path
import logging

# ── make project-root importable so we can reuse config / face_engine ──
PROJECT_ROOT = Path(__file__).resolve().parents[1]
VISION_WORKER_DIR = PROJECT_ROOT / "vision-worker"
sys.path.insert(0, str(VISION_WORKER_DIR))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("reindex")

# ── lazy imports (require packages installed in vision-worker venv) ──
try:
    import cv2
    import numpy as np
    import psycopg2
    from pgvector.psycopg2 import register_vector
    from insightface.app import FaceAnalysis
except ImportError as exc:
    log.error(
        f"Missing dependency: {exc}\n"
        "Run:  pip install insightface onnxruntime opencv-python numpy psycopg2-binary pgvector python-dotenv"
    )
    sys.exit(1)

# ── settings ──────────────────────────────────────────────────────────
INFERENCE_DEVICE = os.getenv("INFERENCE_DEVICE", "cpu")
ENROLLED_DIR = PROJECT_ROOT / "data" / "enrolled_photos"

POSTGRES_DSN = dict(
    dbname=os.getenv("POSTGRES_DB", "attendance_db"),
    user=os.getenv("POSTGRES_USER", "starbase"),
    password=os.getenv("POSTGRES_PASSWORD", "starbase_dev_password"),
    host=os.getenv("POSTGRES_HOST", "localhost"),
    port=int(os.getenv("POSTGRES_PORT", "5432")),
)


# ── InsightFace loader ─────────────────────────────────────────────────
def load_model() -> FaceAnalysis:
    if INFERENCE_DEVICE == "cuda":
        name, providers, ctx_id, det_size = (
            "buffalo_l",
            ["CUDAExecutionProvider", "CPUExecutionProvider"],
            0,
            (640, 640),
        )
    else:
        name, providers, ctx_id, det_size = (
            "buffalo_sc",
            ["CPUExecutionProvider"],
            -1,
            (320, 320),
        )
    log.info(f"Loading InsightFace model '{name}' on '{INFERENCE_DEVICE}'")
    app = FaceAnalysis(name=name, providers=providers, ctx_id=ctx_id, det_size=det_size)
    app.prepare(ctx_id=ctx_id)
    log.info("Model ready.")
    return app


def l2_norm(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def embed_image(app: FaceAnalysis, path: Path) -> np.ndarray | None:
    """Return L2-normed 512-D embedding or None if exactly 1 face is not found."""
    img_bgr = cv2.imread(str(path))
    if img_bgr is None:
        log.warning(f"  ⚠  Could not read image: {path.name}")
        return None
    rgb = img_bgr[:, :, ::-1]
    faces = app.get(rgb)
    if len(faces) != 1:
        log.warning(
            f"  ⚠  Skipping {path.name} — expected 1 face, found {len(faces)}"
        )
        return None
    return l2_norm(faces[0].embedding.astype(np.float32))


# ── main ───────────────────────────────────────────────────────────────
def main() -> int:
    log.info("=" * 60)
    log.info("  Starbase Vision — Embedding Re-index Utility")
    log.info(f"  INFERENCE_DEVICE : {INFERENCE_DEVICE}")
    log.info(f"  ENROLLED_DIR     : {ENROLLED_DIR}")
    log.info("=" * 60)

    # ── connect DB ────────────────────────────────────────────────────
    try:
        conn = psycopg2.connect(**POSTGRES_DSN)
        register_vector(conn)
        conn.autocommit = False
        log.info("PostgreSQL connection established.")
    except Exception as exc:
        log.error(f"Database connection failed: {exc}")
        return 1

    # ── load model ────────────────────────────────────────────────────
    try:
        face_app = load_model()
    except Exception as exc:
        log.error(f"Model load failed: {exc}")
        conn.close()
        return 1

    # ── discover employee folders ─────────────────────────────────────
    if not ENROLLED_DIR.exists():
        log.warning(f"Enrolled photos directory does not exist: {ENROLLED_DIR}")
        log.info("Nothing to re-index. Exiting cleanly.")
        conn.close()
        return 0

    emp_dirs = sorted([d for d in ENROLLED_DIR.iterdir() if d.is_dir()])
    if not emp_dirs:
        log.info("No employee folders found. Nothing to re-index.")
        conn.close()
        return 0

    log.info(f"Found {len(emp_dirs)} employee folder(s) to process.\n")

    # ── audit counters ────────────────────────────────────────────────
    total_employees = 0
    total_embeddings = 0
    warn_employees: list[str] = []
    skip_employees: list[str] = []

    for emp_dir in emp_dirs:
        erp_code = emp_dir.name
        image_files = sorted(
            f for f in emp_dir.iterdir()
            if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        )

        log.info(f"── {erp_code} ({len(image_files)} image(s))")

        if not image_files:
            log.warning(f"  ⚠  No images in folder — skipping.")
            skip_employees.append(erp_code)
            continue

        # ── look up employee_id ───────────────────────────────────────
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM employees WHERE erp_emp_code = %s;", (erp_code,)
            )
            row = cur.fetchone()

        if row is None:
            log.warning(f"  ⚠  No employee record found in DB for '{erp_code}' — skipping.")
            skip_employees.append(erp_code)
            continue

        emp_id: int = row[0]
        embeddings: list[tuple[np.ndarray, str]] = []
        had_warnings = False

        for img_path in image_files:
            emb = embed_image(face_app, img_path)
            if emb is None:
                had_warnings = True
                continue
            angle_tag = img_path.stem  # e.g. "01_front"
            embeddings.append((emb, angle_tag))
            log.info(f"    ✓  {img_path.name}")

        if not embeddings:
            log.warning(
                f"  ✗  No valid embeddings produced for {erp_code} — "
                "face_embeddings table NOT modified for this employee."
            )
            skip_employees.append(erp_code)
            continue

        # ── atomic replace inside a transaction ───────────────────────
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM face_embeddings WHERE employee_id = %s;", (emp_id,)
                )
                for emb, angle_tag in embeddings:
                    cur.execute(
                        """
                        INSERT INTO face_embeddings (employee_id, embedding, angle_tag)
                        VALUES (%s, %s, %s);
                        """,
                        (emp_id, emb, angle_tag),
                    )
            conn.commit()
            log.info(
                f"  ✅  {erp_code}: {len(embeddings)} embedding(s) written to DB."
            )
        except Exception as exc:
            conn.rollback()
            log.error(f"  ✗  DB error for {erp_code}: {exc} — rolled back.")
            skip_employees.append(erp_code)
            continue

        total_employees += 1
        total_embeddings += len(embeddings)
        if had_warnings:
            warn_employees.append(erp_code)

    conn.close()

    # ── audit report ──────────────────────────────────────────────────
    log.info("")
    log.info("=" * 60)
    log.info("  RE-INDEX AUDIT REPORT")
    log.info("=" * 60)
    log.info(f"  Employees re-indexed   : {total_employees}")
    log.info(f"  Total embeddings saved : {total_embeddings}")
    if warn_employees:
        log.info(f"  Employees with photo warnings : {', '.join(warn_employees)}")
    if skip_employees:
        log.info(f"  Employees skipped/failed      : {', '.join(skip_employees)}")
    log.info("=" * 60)
    log.info("  Re-index complete.")

    return 0


if __name__ == "__main__":
    sys.exit(main())

