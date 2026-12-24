"""
cleanup.py – data-retention job: delete face/activity snapshots older than RETENTION_DAYS.

  python cleanup.py            # delete
  python cleanup.py --dry-run  # only report what would be deleted

Deletes (all older than RETENTION_DAYS, default 30):
  * flagged_reviews already approved/rejected, plus their crop files
    (pending reviews are kept until HR acts; approved punches stay in attendance_events)
  * activity_events rows, plus their snapshot files
  * any other file in data/flagged_captures/ not referenced by a remaining row
Attendance records and enrolled photos are never touched here.
Schedule daily with Windows Task Scheduler (see README).
"""
import argparse
import logging
import os
import time
from pathlib import Path

from database import get_conn, snapshot_name

FLAGGED_DIR = Path(__file__).resolve().parents[1] / "data" / "flagged_captures"
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "30"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def run(dry_run: bool, days: int = RETENTION_DAYS) -> dict:
    if days < 1:
        raise ValueError("RETENTION_DAYS must be at least 1")
    conn = get_conn()
    with conn.cursor() as cur:
        params = (f"{days} days",)
        if dry_run:
            cur.execute("SELECT snapshot_path FROM flagged_reviews WHERE status <> 'pending' "
                        "AND captured_at < NOW() - %s::interval", params)
            reviews = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT snapshot_path FROM activity_events WHERE event_time < NOW() - %s::interval", params)
            activity = [r[0] for r in cur.fetchall()]
        else:
            cur.execute("DELETE FROM flagged_reviews WHERE status <> 'pending' "
                        "AND captured_at < NOW() - %s::interval RETURNING snapshot_path", params)
            reviews = [r[0] for r in cur.fetchall()]
            cur.execute("DELETE FROM activity_events WHERE event_time < NOW() - %s::interval "
                        "RETURNING snapshot_path", params)
            activity = [r[0] for r in cur.fetchall()]
        # Names still in use after this run (dry run: excluding the rows that would go)
        cur.execute("SELECT snapshot_path FROM flagged_reviews UNION ALL SELECT snapshot_path FROM activity_events")
        doomed = {snapshot_name(p) for p in reviews + activity}
        keep = {snapshot_name(r[0]) for r in cur.fetchall()} - (doomed if dry_run else set())
    if not dry_run:
        conn.commit()
    conn.close()

    cutoff = time.time() - days * 86400
    files = [f for f in FLAGGED_DIR.glob("*") if f.is_file() and f.name not in keep
             and (f.name in doomed or f.stat().st_mtime < cutoff)]
    if not dry_run:
        for f in files:
            f.unlink(missing_ok=True)

    summary = {"reviews": len(reviews), "activity_events": len(activity), "files": len(files), "dry_run": dry_run}
    logging.info(f"Retention ({days} days): {summary}")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    run(parser.parse_args().dry_run)
