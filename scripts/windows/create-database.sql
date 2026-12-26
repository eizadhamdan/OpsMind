DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'opsmind') THEN
    CREATE ROLE opsmind LOGIN CREATEDB PASSWORD 'opsmind';
  END IF;
END $$;
SELECT 'CREATE DATABASE opsmind OWNER opsmind'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'opsmind')\gexec
GRANT ALL PRIVILEGES ON DATABASE opsmind TO opsmind;
