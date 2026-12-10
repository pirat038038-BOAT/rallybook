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
