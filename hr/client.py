"""Launch an isolated stdio MCP process with the employee connection only."""

import asyncio
import json
import os
import sys

from . import LeaveBalance


class AccessDenied(Exception):
    pass


class ServiceUnavailable(Exception):
    pass


def transport(dsn: str):
    from fastmcp.client.transports import StdioTransport

    return StdioTransport(
        command=sys.executable,
        args=["-m", "hr.server"],
        env={"EMPLOYEE_DATABASE_URL": dsn, "FASTMCP_LOG_LEVEL": "CRITICAL"},
        keep_alive=False,
    )


async def fetch_balance(dsn: str, employee_id: str | None) -> LeaveBalance:
    from fastmcp import Client
    from fastmcp.exceptions import ToolError

    args = {"employee_id": employee_id} if employee_id else {}
    try:
        async with asyncio.timeout(20), Client(transport(dsn)) as client:
            result = await client.call_tool("get_leave_balance", args)
            return LeaveBalance.model_validate_json(
                json.dumps(result.structured_content)
            )
    except ToolError as exc:
        if str(exc) == "Access denied.":
            raise AccessDenied from None
        raise ServiceUnavailable from None
    except Exception as exc:
        # Never reflect transport diagnostics or credentials in the answer.
        raise ServiceUnavailable from exc


def get_balance(employee_id: str | None) -> LeaveBalance:
    dsn = os.getenv("EMPLOYEE_DATABASE_URL")
    if not dsn:
        raise ServiceUnavailable
    return asyncio.run(fetch_balance(dsn, employee_id))
