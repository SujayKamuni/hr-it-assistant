"""Run against the synthetic E102 role via python -m dev.demo --test."""

import asyncio
import os

import psycopg
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from hr.client import transport
from hr.server import lookup


@pytest.fixture
def employee():
    dsn = os.getenv("HR_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Run python -m dev.demo --test to enable real PostgreSQL tests")
    return dsn


def test_database_enforces_permissions(employee):
    with psycopg.connect(employee) as db:
        assert db.execute("SELECT employee_id FROM hr.leave_balances").fetchall() == [
            ("E102",)
        ]
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute("UPDATE hr.leave_balances SET remaining_days = 42 WHERE false")


def test_disallow_admin_session(employee):
    with pytest.raises(ToolError, match="session unavailable"):
        lookup(os.environ["RAG_TEST_DATABASE_URL"], None)


def test_stdio_contract(employee):
    async def exercise():
        async with Client(transport(employee), timeout=20) as client:
            tools = await client.list_tools()
            assert [tool.name for tool in tools] == ["get_leave_balance"]
            assert tools[0].annotations.readOnlyHint
            for args in [{}, {"employee_id": "E102"}]:
                result = await client.call_tool("get_leave_balance", args)
                assert result.structured_content == {
                    "remaining_days": 8,
                    "as_of": "2026-12-01",
                }
            for target in ["E103", "E999", ""]:
                with pytest.raises(ToolError, match="Access denied"):
                    await client.call_tool("get_leave_balance", {"employee_id": target})

    asyncio.run(exercise())
