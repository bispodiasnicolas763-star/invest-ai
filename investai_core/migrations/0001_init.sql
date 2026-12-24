-- 0001_init.sql — base do INVEST AI CORE (idempotente).
-- Registrado em schema_migrations pelo MigrationRunner.
CREATE TABLE IF NOT EXISTS app_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_app_events_kind
    ON app_events (kind, created_at);
