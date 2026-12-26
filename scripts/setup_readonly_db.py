"""Idempotent setup of the read-only PostgreSQL user opspilot_ro."""

import os
import subprocess
import sys
from dotenv import load_dotenv

load_dotenv()


def main() -> None:
    ro_password = os.getenv("POSTGRES_RO_PASSWORD", "opspilot_ro_pass")
    if not ro_password:
        print("POSTGRES_RO_PASSWORD must not be empty", file=sys.stderr)
        sys.exit(1)

    safe_pw = ro_password.replace("'", "''")
    sql = f"""
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'opspilot_ro') THEN
        CREATE ROLE opspilot_ro WITH LOGIN PASSWORD '{safe_pw}';
    ELSE
        ALTER ROLE opspilot_ro WITH LOGIN PASSWORD '{safe_pw}';
    END IF;
END
$$;
GRANT CONNECT ON DATABASE payments TO opspilot_ro;
GRANT USAGE ON SCHEMA public TO opspilot_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO opspilot_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO opspilot_ro;
GRANT pg_read_all_stats TO opspilot_ro;
REVOKE CREATE ON SCHEMA public FROM opspilot_ro;
"""
    proc = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "opspilot",
            "-d",
            "payments",
            "-v",
            "ON_ERROR_STOP=1",
        ],
        input=sql,
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        sys.exit(proc.returncode)
    print("opspilot_ro configured successfully (idempotent).")


if __name__ == "__main__":
    main()
