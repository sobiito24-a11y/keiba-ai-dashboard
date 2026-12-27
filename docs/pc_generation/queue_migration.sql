-- Run manually as the SAME owner role as the Dashboard archive DSN.
-- Do not run until user authorizes setup; do not expose this schema through Data API.
BEGIN;
CREATE SCHEMA IF NOT EXISTS keiba_pc_generation;
REVOKE ALL ON SCHEMA keiba_pc_generation FROM PUBLIC;
CREATE TABLE IF NOT EXISTS keiba_pc_generation.jobs (
 id TEXT PRIMARY KEY CHECK(id ~ '^[0-9a-f]{32}$'), day TEXT NOT NULL CHECK(day ~ '^\d{4}-\d{2}-\d{2}$'),
 mode TEXT NOT NULL CHECK(mode IN ('all','nar','jra')),
 status TEXT NOT NULL CHECK(status IN ('queued','running','copied','failed','expired')),
 created_at BIGINT NOT NULL, started_at BIGINT, finished_at BIGINT,
 filename TEXT, race_count INTEGER, sha256 TEXT, result_kind TEXT,
 CHECK(race_count IS NULL OR race_count BETWEEN 1 AND 200),
 CHECK(sha256 IS NULL OR sha256 ~ '^[0-9a-f]{64}$'),
 CHECK(result_kind IS NULL OR result_kind IN ('generated','existing'))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pc_generation_active ON keiba_pc_generation.jobs ((1)) WHERE status IN ('queued','running');
REVOKE ALL ON TABLE keiba_pc_generation.jobs FROM PUBLIC;
ALTER TABLE keiba_pc_generation.jobs ENABLE ROW LEVEL SECURITY;
COMMIT;
-- Separately create a NEW, login-only, no-inheritance restricted role (keiba_pc_worker)
-- with a strong password set privately by the operator. NEVER use the archive/admin DSN on the PC.
-- As table owner, after creating that role, apply these grants:
-- GRANT USAGE ON SCHEMA keiba_pc_generation TO keiba_pc_worker;
-- GRANT SELECT ON keiba_pc_generation.jobs TO keiba_pc_worker;
-- GRANT UPDATE(status,started_at,finished_at,filename,race_count,sha256,result_kind) ON keiba_pc_generation.jobs TO keiba_pc_worker;
-- CREATE POLICY pc_worker_read ON keiba_pc_generation.jobs FOR SELECT TO keiba_pc_worker USING (true);
-- CREATE POLICY pc_worker_update ON keiba_pc_generation.jobs FOR UPDATE TO keiba_pc_worker USING (status IN ('queued','running')) WITH CHECK (status IN ('running','copied','failed','expired'));
-- Verify worker has no archive privileges and no INSERT/DELETE/job day/mode modification before enabling.
