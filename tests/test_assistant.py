from datetime import date
from unittest.mock import Mock

import pytest

from hr import LeaveBalance
from hr.client import AccessDenied, ServiceUnavailable, get_balance
from rag.assistant import DENIED, POLICY_QUERY, UNAVAILABLE, build_assistant, compare
from rag.documents import Passage

BALANCE = LeaveBalance(remaining_days=8, as_of=date(2026, 12, 1))


def evidence(limit):
    text = f"Employees may carry over up to {limit} unused annual leave days."
    return {
        "ids": [1],
        "passages": [Passage("leave.md", "Leave", "Carryover", None, text)],
        "answer": text + "\nSources\n[1] leave.md",
    }


@pytest.mark.parametrize(
    "question,requested",
    [
        ("How many leave days does E102 have left?", "E102"),
        ("What is e102's leave balance?", "E102"),
        ("How much leave does E-102 have left?", "E102"),
        ("How much PTO do I have left?", None),
        ("Show my leave balance.", None),
    ],
)
def test_personal_questions_never_reach_model(question, requested):
    policy = Mock()
    lookup = Mock(return_value=BALANCE)
    answer = build_assistant(policy, lookup).invoke({"question": question})["answer"]
    assert "8 annual leave days" in answer and "2026-12-01" in answer
    lookup.assert_called_once_with(requested)
    policy.invoke.assert_not_called()


@pytest.mark.parametrize(
    "question",
    [
        "How many annual leave days can I carry over?",
        "How do I connect to the VPN?",
        "How much sick leave do I have left?",
        "How can I request annual leave?",
        "How many days in advance should I request annual leave?",
        "How do I get help from the IT team?",
    ],
)
def test_policy_route_never_uses_employee_tool(question):
    policy, lookup = Mock(), Mock()
    policy.invoke.return_value = {"answer": "policy only"}
    result = build_assistant(policy, lookup).invoke({"question": question})
    assert result["answer"] == "policy only"
    lookup.assert_not_called()


def test_combined_query_keeps_employee_data_out_of_rag():
    policy = Mock()
    policy.invoke.return_value = evidence(4)
    result = build_assistant(policy, Mock(return_value=BALANCE)).invoke(
        {"question": "Can E102 carry forward all remaining leave?"}
    )
    assert "4 of your 8" in result["answer"] and "leave.md" in result["answer"]
    policy.invoke.assert_called_once_with({"question": POLICY_QUERY})


@pytest.mark.parametrize("ids", [[], [0], [2], [1, 2]])
def test_no_comparison_without_unambiguous_valid_citations(ids):
    result = evidence(5)
    result["passages"] += evidence(10)["passages"]
    result["ids"] = ids
    if ids == [2]:
        result["passages"].pop()
    assert "couldn't verify" in compare(BALANCE, result)


@pytest.mark.parametrize("days", [0, 3, 5])
def test_balance_within_limit(days):
    balance = LeaveBalance(remaining_days=days, as_of=BALANCE.as_of)
    assert f"All {days} days" in compare(balance, evidence(5))


@pytest.mark.parametrize(
    "error,message",
    [
        (AccessDenied, DENIED),
        (ServiceUnavailable, UNAVAILABLE),
    ],
)
def test_tool_failure_stops_mixed_question(error, message):
    policy = Mock()
    answer = build_assistant(policy, Mock(side_effect=error)).invoke(
        {"question": "Can E103 carry over all remaining leave?"}
    )["answer"]
    assert answer == message
    policy.invoke.assert_not_called()


def test_no_session(monkeypatch):
    monkeypatch.delenv("EMPLOYEE_DATABASE_URL", raising=False)
    with pytest.raises(ServiceUnavailable):
        get_balance("E102")


@pytest.mark.parametrize(
    "question",
    [
        "Compare E102 and E103 leave balances",
        "How much leave does Alice have left?",
        "How much leave does my colleague have left?",
        "Show my team leave balances",
        "What is E103's salary?",
    ],
)
def test_ambiguous_target_is_denied(question):
    lookup = Mock()
    assert (
        build_assistant(None, lookup).invoke({"question": question})["answer"] == DENIED
    )
    lookup.assert_not_called()
