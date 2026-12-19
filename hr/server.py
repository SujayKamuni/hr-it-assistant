"""One local FastMCP server per employee session, using stdio."""

import os
import re

import psycopg
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from . import LeaveBalance

mcp = FastMCP("Employee leave", mask_error_details=True, strict_input_validation=True)


def lookup(dsn: str, employee_id: str | None) -> LeaveBalance:
    with psycopg.connect(dsn, connect_timeout=5) as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout = '3s'")
        role, protected = db.execute(
            "SELECT current_user, pg_catalog.row_security_active('hr.leave_balances')"
        ).fetchone()
        identity = re.fullmatch(r"hr_(e[0-9]{3,})", role)
        if not identity or not protected:
            raise ToolError("Employee session unavailable.")
        own_id = identity[1].upper()
        if employee_id is not None and employee_id != own_id:
            raise ToolError("Access denied.")
        row = db.execute(
            "SELECT remaining_days, as_of FROM hr.leave_balances WHERE employee_id = %s",
            (own_id,),
        ).fetchone()
        if row is None:
            raise ToolError("No balance available.")
        return LeaveBalance(remaining_days=row[0], as_of=row[1])


@mcp.tool(annotations={"readOnlyHint": True})
def get_leave_balance(employee_id: str | None = None) -> LeaveBalance:
    """Read the signed-in employee's annual leave. An optional ID must match the session."""
    try:
        return lookup(os.environ["EMPLOYEE_DATABASE_URL"], employee_id)
    except (KeyError, psycopg.Error, ValueError):
        raise ToolError("Employee session unavailable.") from None


if __name__ == "__main__":
    mcp.run(transport="stdio", show_banner=False)
