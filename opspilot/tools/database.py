"""Read-only PostgreSQL diagnostic tool using opspilot_ro."""

import os
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from opspilot.tools.base import ToolResult


def check_db_diagnostics(
    database_url: str | None = None,
    timeout_seconds: int = 5,
) -> ToolResult:
    """Inspect PostgreSQL health, max_connections, and pg_stat_activity (no raw SQL)."""
    ro_pw = os.getenv("POSTGRES_RO_PASSWORD", "opspilot_ro_pass")
    url = database_url or os.getenv(
        "PAYMENT_RO_DATABASE_URL",
        f"postgresql+psycopg2://opspilot_ro:{ro_pw}@127.0.0.1:5432/payments",
    )
    engine = create_engine(
        url,
        connect_args={"connect_timeout": timeout_seconds},
        pool_pre_ping=True,
        future=True,
    )
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            max_conn = conn.execute(text("SHOW max_connections")).scalar_one()
            rows = conn.execute(
                text(
                    "SELECT pid, backend_start, state "
                    "FROM pg_stat_activity "
                    "WHERE datname = current_database() "
                    "AND application_name = :app_name"
                ),
                {"app_name": "opspilot-payment-service"},
            ).fetchall()
            sessions = [
                {
                    "pid": int(r[0]),
                    "backend_start": r[1].isoformat() if r[1] else "",
                    "state": str(r[2] or "unknown"),
                }
                for r in rows
            ]
            states: dict[str, int] = {}
            for s in sessions:
                states[s["state"]] = states.get(s["state"], 0) + 1
            total_connections = len(sessions)

        return ToolResult(
            tool_name="check_db_diagnostics",
            status="ok",
            source="postgres:payments",
            data={
                "db_reachable": True,
                "max_connections": int(max_conn),
                "total_connections": total_connections,
                "connections_by_state": states,
                "sessions": sessions,
            },
        )
    except OperationalError as exc:
        msg = str(exc)
        status_val = "timeout" if "timeout" in msg.lower() else "error"
        return ToolResult(
            tool_name="check_db_diagnostics",
            status=status_val,
            source="postgres:payments",
            error=msg[:500],
        )
    except Exception as exc:
        return ToolResult(
            tool_name="check_db_diagnostics",
            status="error",
            source="postgres:payments",
            error=str(exc)[:500],
        )
    finally:
        engine.dispose()
