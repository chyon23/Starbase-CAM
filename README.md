# Starbase Vision Attendance

Automated facial-recognition attendance and ERP-sync system for **Starbase Dhaka**, **Coal and Coffee**, **Skyfall**, and **Data Sis Limited**.

---

## Repository Layout

```
starbase-vision-attendance/
├── docker-compose.yml          # PostgreSQL (pgvector) + Redis
├── database/init.sql           # Schema: employees, face_embeddings, attendance_events, flagged_reviews
├── .env / .env.example         # All runtime config — never commit secrets
├── vision-worker/              # Python face-recognition attendance loop
├── backend-api/                # FastAPI REST service + ERP sync worker
├── admin-dashboard/            # React 18 + Vite + Tailwind admin UI
├── scripts/
│   └── reindex_embeddings.py   # GPU migration utility (re-computes all embeddings)
└── data/
    ├── enrolled_photos/        # Archived raw JPEGs per employee
    └── flagged_captures/       # Borderline face crops pending HR review
```

---

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Docker Desktop | ≥ 4.x | Runs PostgreSQL + Redis |
| Python | ≥ 3.11 | vision-worker + backend-api |
| Node.js | ≥ 20 LTS | admin-dashboard |

---

## Quick Start — Docker (recommended)

Database, Redis, backend API and dashboard run in Docker and restart by themselves after a reboot, as long as Docker Desktop is set to start with Windows (Docker Desktop → Settings → General → *Start Docker Desktop when you sign in*).

```powershell
# Builds the images the first time (several minutes), then starts everything
docker compose up -d --build
```

Or double-click `start_all.bat`. Then open http://localhost:5173.

- The first backend start downloads the face and CLIP models (~600 MB) into Docker volumes, so allow a few minutes before the dashboard shows data. Watch progress with `docker compose logs -f backend`.
- The vision worker still runs on Windows (`run_vision_worker.bat`), because Docker on Windows cannot open a USB/laptop webcam. It reaches the database and Redis on `localhost`.
- Ports are bound to this PC only, and the backend has no host port (port 8000 stays free for a dev backend). To let HR open the dashboard from other PCs, change the dashboard port in `docker-compose.yml` to `"5173:80"`.
- After pulling new code, rebuild with `docker compose up -d --build`.
- Inside Docker, `localhost` in `ERP_WEBHOOK_URL` means the backend container itself; use the ERP server's real address (or `host.docker.internal` for a service on this PC).

The manual setup below is still useful for development (hot reload).

---

## (a) Local Laptop CPU + Webcam Demo — 4 Commands

> **Runs entirely on CPU using the built-in webcam. No GPU required.**

```powershell
# 1. Start the database and cache
docker compose up -d

# 2. Install and launch the backend API
cd backend-api
python -m venv .venv && .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --port 8000 --reload

# 3. In a new terminal — start the vision worker
cd vision-worker
python -m venv .venv && .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python worker.py

# 4. In a new terminal — start the admin dashboard
cd admin-dashboard
npm install
npm run dev
# Open http://localhost:5173
```

> **Default `.env` values used here:**
> - `INFERENCE_DEVICE=cpu` → `buffalo_sc` model, 320×320 det_size
> - `CAMERA_SOURCE=0` → USB/built-in webcam via DirectShow
> - `ERP_DRY_RUN=true` → logs ERP payloads, no live POST
> - `HEADLESS_MODE=false` → shows OpenCV preview window

---

## (b) Switching to NVIDIA GPU Server + RTSP IP Camera

### Step 1 — Update `.env`

```dotenv
INFERENCE_DEVICE=cuda
CAMERA_SOURCE=rtsp://admin:password@192.168.1.64:554/stream1
CAMERA_ID=starbase_entrance_01
```

### Step 2 — Re-index all enrolled face embeddings

The `buffalo_l` CUDA model produces embeddings in a **different weight distribution** than `buffalo_sc` (CPU). All existing embeddings must be recomputed from the archived raw JPEGs before the worker can match faces accurately.

```powershell
# From the project root, with the vision-worker venv active:
cd vision-worker
.\.venv\Scripts\Activate.ps1

cd ..
python scripts/reindex_embeddings.py
```

**Expected output:**
```
==========================================================
  Starbase Vision — Embedding Re-index Utility
  INFERENCE_DEVICE : cuda
  ENROLLED_DIR     : ...\data\enrolled_photos
==========================================================
Loading InsightFace model 'buffalo_l' on 'cuda'
Model ready.
Found 12 employee folder(s) to process.
── EMP-001 (5 image(s))
    ✓  01_front.jpg
    ✓  02_slight_left.jpg
    ...
  ✅  EMP-001: 5 embedding(s) written to DB.
...
==========================================================
  RE-INDEX AUDIT REPORT
  Employees re-indexed   : 12
  Total embeddings saved : 56
==========================================================
```

### Step 3 — Restart the services

```powershell
# Stop worker, restart with CUDA env active
python worker.py

# Restart API (also reads INFERENCE_DEVICE for enrollment endpoint)
uvicorn main:app --port 8000
```

> **Why both services read `INFERENCE_DEVICE`:**  
> The `/api/enroll` endpoint uses the same InsightFace model to compute embeddings when enrolling new staff. If the worker uses CUDA (`buffalo_l`) but the API uses CPU (`buffalo_sc`), embeddings will be in incompatible vector spaces and cosine similarity will return junk. `ARCHITECTURE.md` rule #2: *Embedding dimension is always 512 — both services MUST share the same model.*

---

## (c) Enabling Live ERP Sync (Shadow Mode → Production)

### Shadow Mode (safe default)

```dotenv
ERP_DRY_RUN=true
```

The ERP sync worker (`erp_sync.py`) logs every payload it *would* POST, marks rows `erp_synced=TRUE`, and never contacts the ERP server. Use this during initial rollout to validate that punch data looks correct in `attendance_events` without affecting payroll.

### Validating Shadow Mode output

```powershell
cd backend-api
python erp_sync.py
# Look for lines like:
# [DRY RUN] Would POST: {"employee_code": "EMP-001", "punch_time": "...", ...}
```

Cross-check a sample of rows in the admin dashboard (**Live Attendance** tab) against HR records. When satisfied:

### Going Live

```dotenv
ERP_DRY_RUN=false
```

```powershell
# Run once manually to sync the backlog
python erp_sync.py

# Schedule for production (Windows Task Scheduler or cron):
# Every 5 minutes:
#   python C:\...\backend-api\erp_sync.py
```

The script retries failed POSTs up to 3 times with exponential back-off (1s → 3s → 7s). Rows that fail all retries remain `erp_synced=FALSE` and will be retried on the next scheduled run.

---

## Confidence Gate Quick Reference

| Cosine Similarity | Action |
|-------------------|--------|
| `> 0.65` | ✅ Verified — Redis lock (300s TTL) → `attendance_events` |
| `0.45 – 0.65` | ⚠️ Borderline — crop saved → `flagged_reviews` (HR review required) |
| `< 0.45` | ❌ Unknown / Guest — silently ignored |

---

### Anti-spoofing (liveness)

Before the gate, every face goes through `vision-worker/liveness.py` (model `models/antispoof_minifas_int8.onnx`, from [facenox/face-antispoof-onnx](https://github.com/facenox/face-antispoof-onnx), Apache-2.0, ~600 KB, CPU). A face that looks like a printed photo or a phone screen is ignored — no attendance, no review — and logged as `🛑 Spoof suspected`.

| Variable | Default | Meaning |
|----------|---------|---------|
| `LIVENESS_ENABLED` | `true` | `false` turns the check off |
| `LIVENESS_THRESHOLD` | `0.5` | Minimum "real" probability. Raise if photos still pass, lower if real staff are rejected |

Works best on frontal, well-lit faces: side-profile frames of real people are often scored as spoof and skipped, and the next frontal frame records attendance. **Calibrate on site**: watch the worker log while staff walk in and while someone holds up a phone photo, then adjust the threshold.

---

## ERP Sync Payload Schema

```json
{
  "employee_code": "EMP-001",
  "punch_time": "2026-11-12T09:03:17+06:00",
  "device_id": "starbase_entrance_01",
  "verification_method": "face_recognition",
  "confidence": 0.8731
}
```

---

## Admin Dashboard Tabs

| Tab | URL | Purpose |
|-----|-----|---------|
| Live Attendance | `/` | KPI cards + searchable table, polls every 4s |
| Staff Enrollment | `/` → Enrollment tab | Webcam capture (5 angles) or file upload → `POST /api/enroll` |
| Flagged Reviews | `/` → Reviews tab | Approve / reject borderline detections |

---

## Dashboard Login

Every API route (and the `/snapshots`, `/enrolled-photos` images) needs a login, except `/healthz`.

| Role | Can do |
|------|--------|
| `admin` | Everything, including enrolling and deactivating staff |
| `hr` | View attendance, reports, AI search; approve/reject flagged reviews |

**Setup (once):**
1. Put a random `AUTH_SECRET` in `.env` — the API refuses to start without it:
   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
2. Create the first admin (prompts for a password, min 10 chars):
   ```powershell
   cd backend-api
   ..\.venv\Scripts\python.exe create_user.py admin --role admin
   ```
   Re-run with the same username to reset a password.

The session is an HttpOnly cookie valid for 12 hours. The dashboard calls the API through the Vite proxy (same origin), so open it at `http://localhost:5173`. When serving over HTTPS, set `COOKIE_SECURE=true`. Five wrong passwords lock that username for 5 minutes.

---

## Privacy & Data Retention

Face photos are sensitive biometric data (Bangladesh Personal Data Protection law).

- **Consent:** enrollment is refused unless the admin ticks the consent box; the time is stored in `employees.consent_at` (NULL for staff enrolled before this existed — collect their consent and re-enroll).
- **Deactivating an employee** (there is no delete) erases their embeddings, enrolled photos and flagged-review crops/rows, and renames them to `Former employee` in activity history. Their name, ERP code and attendance punches stay for payroll. It is refused while they have pending reviews. Activity snapshots stay until the retention cleanup. Enroll them again to reactivate.
- **Retention:** `backend-api/cleanup.py` deletes resolved review crops, activity snapshots/rows and unreferenced files in `data/flagged_captures/` older than `RETENTION_DAYS` (default 30). Pending reviews, attendance and enrolled photos are never touched.
  ```powershell
  cd backend-api
  ..\.venv\Scripts\python.exe cleanup.py --dry-run   # see what would go
  ..\.venv\Scripts\python.exe cleanup.py             # delete
  ```
  Schedule it daily (run once in an admin PowerShell):
  ```powershell
  schtasks /Create /SC DAILY /ST 02:00 /TN "Starbase Retention" /TR "\"D:\Starbase CAM\.venv\Scripts\python.exe\" \"D:\Starbase CAM\backend-api\cleanup.py\""
  ```

---

## Useful Commands

```powershell
# Check DB health
docker compose exec db psql -U starbase -d attendance_db -c "\dt"

# View today's attendance directly in DB
docker compose exec db psql -U starbase -d attendance_db \
  -c "SELECT * FROM daily_attendance_summary WHERE work_date = CURRENT_DATE;"

# Flush Redis locks (useful for testing)
docker compose exec redis redis-cli FLUSHALL

# Re-index embeddings (CPU)
python scripts/reindex_embeddings.py

# Run ERP sync once manually
cd backend-api && python erp_sync.py
```

---

## Environment Variable Reference

| Variable | Default | Description |
|----------|---------|-------------|
| `INFERENCE_DEVICE` | `cpu` | `cpu` → buffalo_sc (320px) \| `cuda` → buffalo_l (640px) |
| `CAMERA_SOURCE` | `0` | `0` = webcam \| `rtsp://...` = IP camera |
| `CAMERA_ID` | `starbase_entrance_01` | Identifier stored in attendance events |
| `BRANCH_NAME` | `Starbase Dhaka` | Branch tag for new enrollments |
| `HEADLESS_MODE` | `false` | `true` = no OpenCV window (server deployment) |
| `ERP_DRY_RUN` | `true` | `true` = log only \| `false` = live ERP POST |
| `ERP_WEBHOOK_URL` | `http://localhost:9000/...` | ERP punch endpoint |
| `ERP_API_KEY` | `dev-token` | Bearer token for ERP auth |
| `POSTGRES_*` | see `.env.example` | PostgreSQL connection details |
| `REDIS_HOST/PORT` | `localhost:6379` | Redis connection |
