CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS api_members (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, kind TEXT NOT NULL,
    declaration TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS api_kind ON api_members(kind,owner);
CREATE TABLE IF NOT EXISTS test_cases (
    id TEXT PRIMARY KEY, definition TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS targets (
    case_id TEXT NOT NULL REFERENCES test_cases(id),
    member_id TEXT NOT NULL REFERENCES api_members(id),
    PRIMARY KEY(case_id,member_id)
);
CREATE INDEX IF NOT EXISTS by_member ON targets(member_id);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES test_cases(id),
    rustolia TEXT NOT NULL, canvas TEXT NOT NULL,
    harness TEXT NOT NULL, probe TEXT NOT NULL,
    started TEXT NOT NULL, finished TEXT,
    outcome TEXT NOT NULL CHECK(outcome IN ('running','match','difference','inconclusive')),
    observations TEXT, error TEXT,
    profile TEXT NOT NULL DEFAULT '' CHECK(profile IN ('','debug','release'))
);
CREATE INDEX IF NOT EXISTS recent_runs ON runs(case_id,rustolia,finished);
CREATE TABLE IF NOT EXISTS verified (
    case_id TEXT NOT NULL, rustolia TEXT NOT NULL,
    harness TEXT NOT NULL, record TEXT NOT NULL,
    profile TEXT NOT NULL DEFAULT '' CHECK(profile IN ('','debug','release')),
    PRIMARY KEY(case_id,rustolia,harness,profile)
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY, subject TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('queued','investigating','blocked','done')),
    notes TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY, head TEXT NOT NULL, reason TEXT NOT NULL,
    started TEXT NOT NULL, finished TEXT, thread TEXT, outcome TEXT NOT NULL
);
PRAGMA user_version = 2;
