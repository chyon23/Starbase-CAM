# Starbase Vision Attendance — Architecture & Engineering Contracts

> **Scope:** Automated facial-recognition attendance and ERP-sync system for  
> Starbase Dhaka · Coal and Coffee · Skyfall · Data Sis Limited

---

## 1. Monorepo Layout

```
starbase-vision-attendance/
├── docker-compose.yml              # Orchestrates all services
├── .env                            # Hardware & source config (never commit secrets)
├── database/
│   └── init.sql                    # Schema bootstrap (PostgreSQL)
├── vision-worker/                  # Face detection & recognition engine
│   ├── Dockerfile
│   ├── requirements.txt            # Python 3.11+, InsightFace, OpenCV, Redis, Psycopg2
│   └── src/
├── backend-api/                    # REST API + ERP sync
│   ├── Dockerfile
│   ├── requirements.txt            # Python 3.11+, FastAPI, Uvicorn, HTTPX, Psycopg2
│   └── src/
├── admin-dashboard/                # HR/admin web UI
│   ├── Dockerfile
│   ├── package.json                # React 18, TypeScript, Vite, Tailwind CSS
│   └── src/
└── data/
    ├── enrolled_photos/            # Source face images per employee (local volume)
    └── flagged_captures/           # Borderline face crops pending HR review (local volume)
```

---

## 2. Hardware & Source Abstraction

All runtime hardware and camera configuration is controlled exclusively via `.env`.  
**No hardware-specific values are hardcoded anywhere in application code.**

### `.env` Reference

| Variable           | Value              | Effect                                                                 |
|--------------------|--------------------|------------------------------------------------------------------------|
| `INFERENCE_DEVICE` | `cpu`              | Model: `buffalo_sc` · Provider: `CPUExecutionProvider` · det_size: `(320, 320)` |
| `INFERENCE_DEVICE` | `cuda`             | Model: `buffalo_l` · Provider: `CUDAExecutionProvider` · det_size: `(640, 640)` |
| `CAMERA_SOURCE`    | `0`                | Laptop / USB webcam                                                    |
| `CAMERA_SOURCE`    | `rtsp://...`       | IP camera RTSP stream                                                  |

### Contract

- **Both `vision-worker` and `backend-api` MUST read `INFERENCE_DEVICE` at startup.**
- This guarantees all face embeddings always live in the **exact same 512-dimensional vector space**, making cosine similarity comparisons valid across services.
- Swapping device type requires only a `.env` change — no code modifications.

---

## 3. Three-Tier Confidence Gate

Every detected face goes through the following decision pipeline based on cosine similarity against enrolled embeddings.

```
Detected Face
      │
      ▼
┌─────────────────────────┐
│  Compute cosine          │
│  similarity vs. DB       │
└────────────┬────────────┘
             │
   ┌─────────┴──────────┐
   │                    │
  > 0.65             0.45–0.65            < 0.45
   │                    │                    │
   ▼                    ▼                    ▼
VERIFIED           BORDERLINE            UNKNOWN
   │                    │                    │
   ▼                    ▼                 Ignore
Acquire atomic      Save face crop      (guest / visitor)
Redis lock          to flagged_captures/
att_lock:{cam}:{emp}     │
TTL = 300s          Insert into
   │                flagged_reviews
   ▼                (rate-limited via
Insert into         Redis TTL = 60s)
attendance_events   — HR review required
```

### Tier Details

#### ✅ Tier 1 — Verified Match (`similarity > 0.65`)
- Acquire an **atomic Redis lock**: key `att_lock:{camera_id}:{emp_id}`, TTL **300 seconds**
- If lock is already held → skip (prevents duplicate punches within 5 minutes)
- On lock acquired → insert record into `attendance_events` table

#### ⚠️ Tier 2 — Borderline Match (`0.45 ≤ similarity ≤ 0.65`)
- Save the face crop image to `data/flagged_captures/`
- Insert a review record into `flagged_reviews` table
- Rate-limited per employee via Redis TTL of **60 seconds** (prevents spam)
- Does **NOT** touch `attendance_events` — HR must approve before it counts

#### ❌ Tier 3 — Unknown / Guest (`similarity < 0.45`)
- Silently ignored — no DB writes, no file saves
- Treats the face as a visitor or unknown person

---

## 4. Database Tables (Contract)

| Table              | Purpose                                              |
|--------------------|------------------------------------------------------|
| `employees`        | Enrolled employee records + 512-dim face embedding   |
| `attendance_events`| Confirmed attendance punches (Tier 1 only)           |
| `flagged_reviews`  | Borderline detections pending HR approval (Tier 2)   |

---

## 5. Service Communication

```
[Camera / RTSP]
      │
      ▼
[vision-worker] ──Redis locks──▶ [Redis]
      │
      ▼ (HTTP POST)
[backend-api] ──────────────────▶ [PostgreSQL]
      │
      ▼ (REST / WebSocket)
[admin-dashboard]
```

---

## 6. Engineering Rules

1. **No hardcoded device, model name, or camera string** anywhere in source code.
2. **Embedding dimension is always 512.** Any model change that breaks this is a breaking change.
3. **`attendance_events` is sacred** — only Tier 1 verified matches write here.
4. **`flagged_reviews` requires HR action** — the system never auto-promotes a borderline match.
5. **Redis is the sole concurrency primitive** — no application-level locks.
6. All services run as non-root inside Docker.
7. `data/` volumes are bind-mounted — never baked into Docker images.

---

*This document is the source of truth. All implementation tasks must conform to these contracts.*

