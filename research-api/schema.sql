-- Isolated database: do not run against personal/finance/project storage.
CREATE TABLE IF NOT EXISTS research_workspace (
 id INTEGER PRIMARY KEY CHECK (id = 1),
 revision INTEGER NOT NULL CHECK (revision >= 1),
 payload TEXT NOT NULL CHECK (length(payload) <= 1000000),
 updated_at TEXT NOT NULL
);

-- Retain the ten most recent replaced revisions, atomically with each update.
CREATE TABLE IF NOT EXISTS research_workspace_history (
 revision INTEGER PRIMARY KEY CHECK (revision >= 1),
 payload TEXT NOT NULL CHECK (length(payload) <= 1000000),
 updated_at TEXT NOT NULL,
 archived_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS research_workspace_archive_before_update
BEFORE UPDATE ON research_workspace
FOR EACH ROW
BEGIN
 INSERT INTO research_workspace_history (revision,payload,updated_at,archived_at)
 VALUES (OLD.revision,OLD.payload,OLD.updated_at,NEW.updated_at);
 DELETE FROM research_workspace_history
 WHERE revision NOT IN (SELECT revision FROM research_workspace_history ORDER BY revision DESC LIMIT 10);
END;

-- Operational audit only; never store workspace contents, credentials or raw errors.
CREATE TABLE IF NOT EXISTS research_backup_runs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 scheduled_at TEXT NOT NULL,
 finished_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK (status IN ('CREATED_VERIFIED','EXISTING_VERIFIED','NO_WORKSPACE','FAILED')),
 revision INTEGER CHECK (revision IS NULL OR revision >= 1),
 error_code TEXT CHECK (error_code IS NULL OR error_code IN ('BINDINGS_REQUIRED','INTEGRITY_FAILED','BACKUP_FAILED')),
 CHECK ((status = 'FAILED' AND error_code IS NOT NULL AND revision IS NULL) OR
        (status = 'NO_WORKSPACE' AND error_code IS NULL AND revision IS NULL) OR
        (status IN ('CREATED_VERIFIED','EXISTING_VERIFIED') AND error_code IS NULL AND revision IS NOT NULL))
);
CREATE TRIGGER IF NOT EXISTS research_backup_runs_retention
AFTER INSERT ON research_backup_runs
BEGIN
 DELETE FROM research_backup_runs
 WHERE id NOT IN (SELECT id FROM research_backup_runs ORDER BY id DESC LIMIT 100);
END;

-- Daily independent integrity review: metadata only, not workspace content.
CREATE TABLE IF NOT EXISTS research_integrity_runs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 scheduled_at TEXT NOT NULL,
 finished_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK (status IN ('VERIFIED','REVIEW_REQUIRED','FAILED')),
 report TEXT CHECK (report IS NULL OR length(report) <= 12000),
 CHECK ((status='FAILED' AND report IS NULL) OR (status!='FAILED' AND report IS NOT NULL))
);
CREATE TRIGGER IF NOT EXISTS research_integrity_runs_retention
AFTER INSERT ON research_integrity_runs
BEGIN
 DELETE FROM research_integrity_runs
 WHERE id NOT IN (SELECT id FROM research_integrity_runs ORDER BY id DESC LIMIT 60);
END;

-- Separate identity mapping per sport. Workspace revision and backup are independent.
CREATE TABLE IF NOT EXISTS research_identity_mapping (
 sport TEXT PRIMARY KEY NOT NULL CHECK (sport IN ('football','tennis','basketball','volleyball','badminton')),
 revision INTEGER NOT NULL CHECK (revision >= 1),
 payload TEXT NOT NULL CHECK (length(payload) <= 1000000),
 updated_at TEXT NOT NULL
);

-- Keep the last ten replaced identity revisions per sport; archive atomically.
CREATE TABLE IF NOT EXISTS research_identity_history (
 sport TEXT NOT NULL CHECK (sport IN ('football','tennis','basketball','volleyball','badminton')),
 revision INTEGER NOT NULL CHECK (revision >= 1),
 payload TEXT NOT NULL CHECK (length(payload) <= 1000000),
 updated_at TEXT NOT NULL,
 archived_at TEXT NOT NULL,
 PRIMARY KEY (sport, revision)
);
CREATE TRIGGER IF NOT EXISTS research_identity_archive_before_update
BEFORE UPDATE ON research_identity_mapping
FOR EACH ROW
BEGIN
 INSERT INTO research_identity_history (sport,revision,payload,updated_at,archived_at)
 VALUES (OLD.sport,OLD.revision,OLD.payload,OLD.updated_at,NEW.updated_at);
 DELETE FROM research_identity_history
 WHERE sport=OLD.sport AND revision NOT IN (
  SELECT revision FROM research_identity_history WHERE sport=OLD.sport ORDER BY revision DESC LIMIT 10
 );
END;

-- Identity job execution history, not mapping contents or notification credentials.
CREATE TABLE IF NOT EXISTS research_identity_job_runs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 kind TEXT NOT NULL CHECK (kind IN ('backup','integrity')),
 scheduled_at TEXT NOT NULL,
 finished_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK (status IN ('VERIFIED','NO_MAPPING','REVIEW_REQUIRED','FAILED')),
 summary TEXT CHECK (summary IS NULL OR length(summary)<=12000),
 error_code TEXT CHECK (error_code IS NULL OR error_code IN ('IDENTITY_BACKUP_BINDINGS_REQUIRED','IDENTITY_BACKUP_READ_FAILED','IDENTITY_BACKUP_FAILED','IDENTITY_INTEGRITY_FAILED','IDENTITY_RESULT_INVALID')),
 CHECK ((kind='backup' AND status!='REVIEW_REQUIRED') OR (kind='integrity' AND status!='NO_MAPPING')),
 CHECK ((status='FAILED' AND error_code IS NOT NULL) OR (status!='FAILED' AND error_code IS NULL AND summary IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS research_identity_job_runs_kind_id ON research_identity_job_runs(kind,id DESC);
CREATE TRIGGER IF NOT EXISTS research_identity_job_runs_retention
AFTER INSERT ON research_identity_job_runs
BEGIN
 DELETE FROM research_identity_job_runs WHERE kind=NEW.kind AND id NOT IN (
 SELECT id FROM research_identity_job_runs WHERE kind=NEW.kind ORDER BY id DESC LIMIT 100
 );
END;

-- Notification attempt history. No webhook URL, secret, payload or response body.
CREATE TABLE IF NOT EXISTS research_identity_notice_runs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 event_type TEXT NOT NULL CHECK (event_type IN ('IDENTITY_BACKUP_FAILED','IDENTITY_INTEGRITY_FAILED','IDENTITY_INTEGRITY_REVIEW_REQUIRED')),
 scheduled_at TEXT NOT NULL,
 attempted_at TEXT NOT NULL,
 finished_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK (status IN ('ACCEPTED','FAILED')),
 error_code TEXT CHECK (error_code IS NULL OR error_code IN ('ALERT_CONFIG_INVALID','ALERT_DELIVERY_FAILED','INVALID_NOTICE')),
 CHECK ((status='ACCEPTED' AND error_code IS NULL) OR (status='FAILED' AND error_code IS NOT NULL))
);
CREATE TRIGGER IF NOT EXISTS research_identity_notice_runs_retention
AFTER INSERT ON research_identity_notice_runs
BEGIN
 DELETE FROM research_identity_notice_runs WHERE id NOT IN (
 SELECT id FROM research_identity_notice_runs ORDER BY id DESC LIMIT 100
 );
END;

-- Scheduled health snapshots: metadata only, independent of mapping payloads.
CREATE TABLE IF NOT EXISTS research_identity_health_runs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 scheduled_at TEXT NOT NULL,
 finished_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK (status IN ('NO_REVIEW_FLAGS','REVIEW_REQUIRED','FAILED')),
 report TEXT CHECK (report IS NULL OR length(report)<=16000),
 error_code TEXT CHECK (error_code IS NULL OR error_code IN ('HEALTH_STORAGE_UNAVAILABLE','HEALTH_CHECK_FAILED','HEALTH_REPORT_INVALID')),
 CHECK ((status='FAILED' AND report IS NULL AND error_code IS NOT NULL) OR
 (status!='FAILED' AND report IS NOT NULL AND error_code IS NULL))
);
CREATE TRIGGER IF NOT EXISTS research_identity_health_runs_retention
AFTER INSERT ON research_identity_health_runs
BEGIN
 DELETE FROM research_identity_health_runs WHERE id NOT IN (
 SELECT id FROM research_identity_health_runs ORDER BY id DESC LIMIT 100
 );
END;

-- Daily application-level operation totals for the owner integrity-batch route.
-- Count attempted R2 calls, including failed calls; not provider billing data.
CREATE TABLE IF NOT EXISTS research_identity_operation_daily (
 day_utc TEXT NOT NULL CHECK (length(day_utc)=10),
 sport TEXT NOT NULL CHECK (sport IN ('football','tennis','basketball','volleyball','badminton')),
 requests INTEGER NOT NULL CHECK (requests>=1),
 successful_requests INTEGER NOT NULL CHECK (successful_requests>=0 AND successful_requests<=requests),
 list_attempts INTEGER NOT NULL CHECK (list_attempts>=0),
 read_attempts INTEGER NOT NULL CHECK (read_attempts>=0),
 updated_at TEXT NOT NULL,
 PRIMARY KEY(day_utc,sport)
);

-- Budget webhook attempt history; acceptance means receiver HTTP success only.
CREATE TABLE IF NOT EXISTS research_budget_notice_runs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 period TEXT NOT NULL CHECK (period IN ('DAILY','MONTH_TO_DATE')),
 period_key TEXT NOT NULL CHECK (length(period_key) IN (7,10)),
 operation TEXT NOT NULL CHECK (operation IN ('LIST','READ')),
 severity TEXT NOT NULL CHECK (severity IN ('WARNING','BUDGET_REACHED')),
 recorded INTEGER NOT NULL CHECK (recorded>=0),
 budget INTEGER NOT NULL CHECK (budget BETWEEN 1 AND 1000000000),
 threshold INTEGER NOT NULL CHECK (threshold IN (70,80,90)),
 scheduled_at TEXT NOT NULL,
 attempted_at TEXT NOT NULL,
 finished_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK (status IN ('ACCEPTED','FAILED')),
 error_code TEXT CHECK (error_code IS NULL OR error_code IN ('BUDGET_ALERT_CONFIG_INVALID','BUDGET_ALERT_REPORT_INVALID','BUDGET_ALERT_DELIVERY_FAILED')),
 CHECK ((status='ACCEPTED' AND error_code IS NULL) OR (status='FAILED' AND error_code IS NOT NULL))
);
CREATE TRIGGER IF NOT EXISTS research_budget_notice_runs_retention
AFTER INSERT ON research_budget_notice_runs
BEGIN
 DELETE FROM research_budget_notice_runs WHERE id NOT IN (
 SELECT id FROM research_budget_notice_runs ORDER BY id DESC LIMIT 500
 );
END;

-- Per-event delivery claims, separate from the bounded attempt audit.
-- Lease expiry permits retry after an ambiguous crash; receiver deduplication remains required.
CREATE TABLE IF NOT EXISTS research_budget_delivery_state (
 event_key TEXT PRIMARY KEY NOT NULL CHECK (length(event_key) BETWEEN 1 AND 200),
 status TEXT NOT NULL CHECK (status IN ('IN_FLIGHT','FAILED','ACCEPTED')),
 attempts INTEGER NOT NULL CHECK (attempts BETWEEN 1 AND 3),
 claim_id TEXT NOT NULL CHECK (length(claim_id)=36),
 lease_until INTEGER NOT NULL CHECK (lease_until>=0),
 next_attempt_at INTEGER NOT NULL CHECK (next_attempt_at>=0),
 updated_at INTEGER NOT NULL CHECK (updated_at>=0)
);

-- Successful batch responses only; separate from overall usage (which includes failed requests).
CREATE TABLE IF NOT EXISTS research_identity_cache_daily (
 day_utc TEXT NOT NULL CHECK (length(day_utc)=10),
 sport TEXT NOT NULL CHECK (sport IN ('football','tennis','basketball','volleyball','badminton')),
 fresh_batches INTEGER NOT NULL CHECK (fresh_batches>=0),
 cached_batches INTEGER NOT NULL CHECK (cached_batches>=0),
 fresh_list_calls INTEGER NOT NULL CHECK (fresh_list_calls>=0),
 cached_rows INTEGER NOT NULL CHECK (cached_rows>=0),
 updated_at TEXT NOT NULL,
 PRIMARY KEY(day_utc,sport),
 CHECK (fresh_batches+cached_batches>=1),
 CHECK (fresh_list_calls>=fresh_batches AND fresh_list_calls<=20*fresh_batches),
 CHECK (cached_rows<=10*cached_batches)
);

-- Successful verification responses with recorded inventory provenance only.
CREATE TABLE IF NOT EXISTS research_identity_cache_daily (
 day_utc TEXT NOT NULL CHECK (length(day_utc)=10),
 sport TEXT NOT NULL CHECK (sport IN ('football','tennis','basketball','volleyball','badminton')),
 fresh_batches INTEGER NOT NULL CHECK (fresh_batches>=0),
 cached_batches INTEGER NOT NULL CHECK (cached_batches>=0),
 fresh_list_calls INTEGER NOT NULL CHECK (fresh_list_calls>=0),
 fresh_rows INTEGER NOT NULL CHECK (fresh_rows>=0),
 cached_rows INTEGER NOT NULL CHECK (cached_rows>=0),
 updated_at TEXT NOT NULL,
 PRIMARY KEY(day_utc,sport)
);
