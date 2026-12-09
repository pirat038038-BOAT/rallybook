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
