-- Isolated database: do not run against personal/finance/project storage.
CREATE TABLE IF NOT EXISTS research_workspace (
 id INTEGER PRIMARY KEY CHECK (id = 1),
 revision INTEGER NOT NULL CHECK (revision >= 1),
 payload TEXT NOT NULL CHECK (length(payload) <= 1000000),
 updated_at TEXT NOT NULL
);
