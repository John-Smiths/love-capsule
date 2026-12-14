CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    gate_hash TEXT NOT NULL,
    admin_hash TEXT NOT NULL,
    gate_version INTEGER NOT NULL DEFAULT 1,
    admin_version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS entries (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    body BLOB NOT NULL,
    created INTEGER NOT NULL,
    published INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('open','key','time','either','both')),
    opens INTEGER,
    key_hash TEXT,
    key_version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS photos (
    id TEXT PRIMARY KEY,
    entry TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    content BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS grants (
    entry TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    browser TEXT NOT NULL,
    version INTEGER NOT NULL,
    expires INTEGER NOT NULL,
    PRIMARY KEY (entry, browser)
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY,
    entry TEXT NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    author TEXT NOT NULL,
    body BLOB NOT NULL,
    created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS hearts (
    entry TEXT PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS attempts (
    scope TEXT NOT NULL,
    address TEXT NOT NULL,
    window INTEGER NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (scope, address, window)
);
CREATE TABLE IF NOT EXISTS drafts (
    slot TEXT PRIMARY KEY,
    content BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS visits (
    browser TEXT PRIMARY KEY,
    expires INTEGER NOT NULL,
    admin_token TEXT
);
