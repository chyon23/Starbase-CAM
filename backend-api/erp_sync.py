"""
erp_sync.py – Standalone resilient background script.

Polls attendance_events WHERE erp_synced = FALSE, formats a JSON payload,
and either logs it (ERP_DRY_RUN=true) or POSTs to ERP with retry logic.

Usage:
    python erp_sync.py          # run once and exit
    watch -n 60 python erp_sync.py   # or run on a cron / schedule
"""

import json
import logging
import time
import httpx
import psycopg2
from config import (
    ERP_WEBHOOK_URL,
    ERP_API_KEY,
    ERP_DRY_RUN,
    POSTGRES_USER,
    POSTGRES_PASSWORD,
    POSTGRES_DB,
    POSTGRES_HOST,
    POSTGRES_PORT,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()],
)

BATCH_SIZE = 50
MAX_RETRIES = 3
RETRY_BACKOFF_S = [1, 3, 7]  # seconds between retries


def get_conn():
    conn = psycopg2.connect(
        dbname=POSTGRES_DB,
        user=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
        host=POSTGRES_HOST,
        port=POSTGRES_PORT,
    )
    conn.autocommit = False
    return conn


def build_payload(row: dict) -> dict:
    return {
        "employee_code": row["erp_emp_code"],
        "punch_time": row["event_time"].isoformat(),
        "device_id": row["camera_id"],
        "verification_method": "face_recognition",
        "confidence": round(float(row["confidence"]), 4),
    }


def post_to_erp(payload: dict) -> bool:
    """POST payload to ERP with retry. Returns True on success."""
    headers = {
        "Authorization": f"Bearer {ERP_API_KEY}",
        "Content-Type": "application/json",
    }
    for attempt, wait in enumerate(RETRY_BACKOFF_S, start=1):
        try:
            resp = httpx.post(ERP_WEBHOOK_URL, json=payload, headers=headers, timeout=10)
            if resp.status_code in (200, 201, 204):
                return True
            logging.warning(
                f"ERP returned HTTP {resp.status_code} (attempt {attempt}/{MAX_RETRIES}): {resp.text[:200]}"
            )
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            logging.warning(f"Network error (attempt {attempt}/{MAX_RETRIES}): {exc}")
        if attempt < MAX_RETRIES:
            time.sleep(wait)
    return False


def sync_batch(conn) -> int:
    """Fetch one batch, push to ERP, mark synced. Returns number of records processed."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT ae.id, ae.employee_id, ae.camera_id, ae.confidence, ae.event_time,
                   e.erp_emp_code
            FROM attendance_events ae
            JOIN employees e ON e.id = ae.employee_id
            WHERE ae.erp_synced = FALSE
            ORDER BY ae.event_time
            LIMIT %s;
            """,
            (BATCH_SIZE,),
        )
        rows = cur.fetchall()
        columns = [desc[0] for desc in cur.description]

    if not rows:
        logging.info("No unsynced records found.")
        return 0

    synced_ids = []
    failed_ids = []

    for row_tuple in rows:
        row = dict(zip(columns, row_tuple))
        payload = build_payload(row)

        if ERP_DRY_RUN:
            logging.info(f"[DRY RUN] Would POST: {json.dumps(payload)}")
            synced_ids.append(row["id"])
        else:
            success = post_to_erp(payload)
            if success:
                logging.info(f"✅ Synced event id={row['id']} emp={row['erp_emp_code']}")
                synced_ids.append(row["id"])
            else:
                logging.error(f"❌ Failed to sync event id={row['id']} – will retry next run")
                failed_ids.append(row["id"])

    # Mark successfully synced rows
    if synced_ids:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE attendance_events SET erp_synced = TRUE WHERE id = ANY(%s);",
                (synced_ids,),
            )
        conn.commit()
        logging.info(f"Marked {len(synced_ids)} record(s) as synced.")

    return len(synced_ids)


def main():
    logging.info(
        f"ERP sync starting | dry_run={ERP_DRY_RUN} | url={ERP_WEBHOOK_URL}"
    )
    try:
        conn = get_conn()
    except Exception as exc:
        logging.error(f"Database connection failed: {exc}")
        return

    try:
        total = sync_batch(conn)
        logging.info(f"ERP sync complete – {total} record(s) processed.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

