-- Bootstrap non-superuser runtime role for PostgreSQL Row-Level Security (RLS).
-- Migrations run as bhorosha_migrator (schema owner / superuser bootstrap).
-- FastAPI API and Refund Worker connect as bhorosha_app (NOSUPERUSER NOBYPASSRLS),
-- so PostgreSQL strictly enforces tenant isolation even on raw SQL queries.

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'bhorosha_app') THEN
    CREATE ROLE bhorosha_app LOGIN PASSWORD 'bhorosha_app_dev_password'
      NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  END IF;
END
$$;

GRANT CONNECT ON DATABASE bhoroshadesk TO bhorosha_app;
GRANT USAGE ON SCHEMA public TO bhorosha_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO bhorosha_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO bhorosha_app;
