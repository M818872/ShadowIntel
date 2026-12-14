CREATE TABLE IF NOT EXISTS tenants (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE
);
INSERT OR IGNORE INTO tenants(id,name) VALUES(1,'default');
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, tenant INTEGER NOT NULL REFERENCES tenants,
    username TEXT NOT NULL, password TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin','analyst','viewer')),
    enabled INTEGER NOT NULL DEFAULT 1,
    UNIQUE(tenant, username)
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY, tenant INTEGER REFERENCES tenants,
    actor TEXT NOT NULL, action TEXT NOT NULL, case_id INTEGER,
    detail TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_tenant ON audit(tenant,id);
CREATE TABLE IF NOT EXISTS attempts (
    bucket TEXT PRIMARY KEY, count INTEGER NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, question TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id),
    source TEXT NOT NULL, subject TEXT NOT NULL, relation TEXT NOT NULL,
    object TEXT NOT NULL, content TEXT NOT NULL, collected TEXT NOT NULL, sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id),
    claim TEXT NOT NULL, confidence TEXT NOT NULL, refs TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS evidence_by_case ON evidence(case_id,sha256);
CREATE INDEX IF NOT EXISTS findings_by_case ON findings(case_id);
ALTER TABLE cases ADD COLUMN tenant INTEGER NOT NULL DEFAULT 1;
ALTER TABLE cases ADD COLUMN created TEXT;
CREATE INDEX cases_by_tenant ON cases(tenant,id);
ALTER TABLE findings ADD COLUMN created TEXT;
ALTER TABLE evidence ADD COLUMN fingerprint TEXT;
ALTER TABLE evidence ADD COLUMN origin TEXT NOT NULL DEFAULT 'legacy';
