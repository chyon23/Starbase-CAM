-- ═══════════════════════════════════════════════════════════════
-- Starbase Vision Attendance — Database Initialization
-- ═══════════════════════════════════════════════════════════════

-- ── Extensions ───────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS vector;


-- ── Table: employees ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS employees (
    id          SERIAL PRIMARY KEY,
    erp_emp_code VARCHAR(50)  UNIQUE NOT NULL,
    full_name    VARCHAR(120) NOT NULL,
    branch_name  VARCHAR(80)  NOT NULL,
    is_active    BOOLEAN      DEFAULT TRUE,
    created_at   TIMESTAMPTZ  DEFAULT NOW()
);


-- When the employee gave consent to biometric processing (NULL = enrolled before consent tracking)
ALTER TABLE employees ADD COLUMN IF NOT EXISTS consent_at TIMESTAMPTZ;


-- ── Table: dashboard_users (admin dashboard login) ─────────────────
CREATE TABLE IF NOT EXISTS dashboard_users (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(60)  UNIQUE NOT NULL,
    password_hash TEXT         NOT NULL,
    role          VARCHAR(10)  NOT NULL CHECK (role IN ('admin', 'hr')),
    is_active     BOOLEAN      DEFAULT TRUE,
    created_at    TIMESTAMPTZ  DEFAULT NOW()
);


-- ── Table: face_embeddings ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS face_embeddings (
    id          SERIAL PRIMARY KEY,
    employee_id INT          NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    embedding   vector(512)  NOT NULL,
    angle_tag   VARCHAR(30)  NOT NULL,
    created_at  TIMESTAMPTZ  DEFAULT NOW()
);

-- HNSW index for fast approximate cosine-similarity search
CREATE INDEX IF NOT EXISTS face_embeddings_embedding_hnsw_idx
    ON face_embeddings
    USING hnsw (embedding vector_cosine_ops);


-- ── Table: attendance_events ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS attendance_events (
    id          BIGSERIAL PRIMARY KEY,
    employee_id INT          NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    camera_id   VARCHAR(50)  NOT NULL,
    confidence  REAL         NOT NULL,
    event_time  TIMESTAMPTZ  DEFAULT NOW(),
    erp_synced  BOOLEAN      DEFAULT FALSE
);


-- ── Table: flagged_reviews ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS flagged_reviews (
    id                   BIGSERIAL PRIMARY KEY,
    suggested_employee_id INT         REFERENCES employees(id) ON DELETE SET NULL,
    camera_id            VARCHAR(50)  NOT NULL,
    confidence           REAL         NOT NULL,
    snapshot_path        TEXT         NOT NULL,
    status               VARCHAR(20)  DEFAULT 'pending',
    captured_at          TIMESTAMPTZ  DEFAULT NOW()
);


-- ── Table: activity_events ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS activity_events (
    id                  BIGSERIAL PRIMARY KEY,
    camera_id           VARCHAR(50)  NOT NULL,
    employee_id         INT          REFERENCES employees(id) ON DELETE SET NULL,
    detected_name       VARCHAR(120) DEFAULT 'Unknown',
    activity_label      VARCHAR(120) NOT NULL,
    objects_detected    JSONB        DEFAULT '[]',
    zone_name           VARCHAR(80)  DEFAULT 'General Area',
    confidence          REAL         DEFAULT 0.8,
    frame_embedding     vector(512),
    snapshot_path       TEXT         NOT NULL,
    event_time          TIMESTAMPTZ  DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS activity_events_embedding_idx
    ON activity_events
    USING hnsw (frame_embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS activity_events_time_idx
    ON activity_events (event_time DESC);

CREATE INDEX IF NOT EXISTS activity_events_activity_idx
    ON activity_events (activity_label);


-- ── View: daily_attendance_summary ───────────────────────────────
CREATE OR REPLACE VIEW daily_attendance_summary AS
SELECT
    e.erp_emp_code,
    e.full_name,
    e.branch_name,
    (ae.event_time AT TIME ZONE 'Asia/Dhaka')::DATE AS work_date,
    MIN(ae.event_time)                               AS first_in,
    MAX(ae.event_time)                               AS last_out,
    COUNT(*)                                         AS total_detections
FROM attendance_events ae
JOIN employees e ON e.id = ae.employee_id
GROUP BY
    e.erp_emp_code,
    e.full_name,
    e.branch_name,
    (ae.event_time AT TIME ZONE 'Asia/Dhaka')::DATE;

