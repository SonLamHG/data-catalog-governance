-- Profiling sandbox initialization.
-- Runs once when the profiling_db container is first created.

-- Schema for sample tables (one schema per dataset to ease cleanup).
CREATE SCHEMA IF NOT EXISTS samples;

-- Metadata table tracking sample lifetime (for TTL cleanup).
CREATE TABLE IF NOT EXISTS sample_registry (
    id BIGSERIAL PRIMARY KEY,
    dataset_id INTEGER NOT NULL,
    schema_name VARCHAR(100) NOT NULL,
    table_name VARCHAR(255) NOT NULL,
    row_count INTEGER NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW() NOT NULL,
    expires_at TIMESTAMPTZ DEFAULT (NOW() + INTERVAL '24 hours') NOT NULL,
    UNIQUE (schema_name, table_name)
);

CREATE INDEX IF NOT EXISTS ix_sample_registry_expires_at ON sample_registry (expires_at);

-- Read-only role for the profiling job (compute-only access).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'profiling_reader') THEN
        CREATE ROLE profiling_reader NOLOGIN;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA samples TO profiling_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA samples TO profiling_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA samples GRANT SELECT ON TABLES TO profiling_reader;
