"""Route self-service questions separately from public policy retrieval."""

import os
import re
from typing import TypedDict

import httpx
import ollama
import psycopg
from langgraph.graph import END, START, StateGraph

from hr import LeaveBalance
from hr.client import AccessDenied, ServiceUnavailable, get_balance

from .graph import build_graph
from .guardrails import check_question, normalize, redact
from .store import PolicyStore

DENIED = "I can only show your own leave balance."
UNAVAILABLE = "I couldn't verify your leave balance. Check your employee session."
POLICY_QUERY = "How many annual leave days can I carry over?"
EMPLOYEE = re.compile(r"\bE[0-9]{3,}\b", re.IGNORECASE)
CARRY = re.compile(r"\b(?:carry|roll)[ -]?(?:over|forward)\b", re.IGNORECASE)


class Question(TypedDict):
    question: str


class Answer(TypedDict):
    answer: str


class Request(Question, Answer, total=False):
    balance: LeaveBalance


def screen(state: Question):
    question = normalize(state["question"])
    question = re.sub(r"\b[eE][ -](\d{3,})\b", r"E\1", question)
    return {"question": question, "answer": check_question(question)}


def route(state: Request) -> str:
    if state["answer"]:
        return "finish"
    question = state["question"].lower()
    ids = set(EMPLOYEE.findall(question))
    if len(ids) > 1:
        return "deny"
    if not re.search(r"\b(?:leaves?|pto|vacation)\b", question):
        return "deny" if ids else "policy"
    if re.search(r"\b(?:colleague|coworker|team|everyone|all employees)\b", question):
        return "deny"
    if re.search(r"\b(?:sick|parental|maternity|unpaid|medical)\b", question):
        return "deny" if ids else "policy"
    if CARRY.search(question):
        personal = ids or re.search(
            r"\b(?:remaining|balance|all my|my unused|days left|my (?:annual )?leave)\b",
            question,
        )
    else:
        personal = re.search(
            r"\b(?:balances?|left|remaining|available|do i have|unused|does e[0-9]+ have)\b",
            question,
        )
        if ids and not personal:
            return "deny"
    if not personal:
        return "policy"
    if not ids and not re.search(r"\b(?:i|my|me|mine)\b", question):
        return "deny"
    return "employee"


def compare(balance: LeaveBalance, policy: dict) -> str:
    """Only calculate from a single explicit limit in the cited evidence."""
    unknown = "I couldn't verify a carryover limit from the policies."
    pattern = r"\bcarry[ -]over up to (\d+) (?:unused )?annual leave days\b"
    limits = set()
    for i in policy["ids"]:
        if not 1 <= i <= len(policy["passages"]):
            return unknown
        text = policy["passages"][i - 1].text
        for number in re.findall(pattern, text.lower()):
            limits.add(int(number))

    if len(limits) != 1:
        return unknown
    limit = limits.pop()
    days = balance.remaining_days
    if days <= limit:
        result = f"All {days} days fit within the carryover limit."
    else:
        result = f"You can carry over {limit} of your {days} days. The other {days - limit} exceed the limit."
    return f"{result}\n\n{policy['answer']}"


def build_assistant(policy_graph, lookup=get_balance):
    def policy(state: Request):
        if policy_graph is None:
            return {"answer": "Set DATABASE_URL to enable policy retrieval."}
        result = policy_graph.invoke({"question": redact(state["question"])})
        return {"answer": result["answer"]}

    def employee(state: Request):
        match = EMPLOYEE.search(state["question"])
        try:
            balance = lookup(match[0].upper() if match else None)
        except AccessDenied:
            return {"answer": DENIED}
        except ServiceUnavailable:
            return {"answer": UNAVAILABLE}
        return {
            "balance": balance,
            "answer": (
                f"You have {balance.remaining_days} annual leave days left as of {balance.as_of}."
                "\nSource: Employee leave database (get_leave_balance)."
            ),
        }

    def carryover(state: Request):
        # Never pass an employee identifier or tool result into the LLM.
        if policy_graph is None:
            return {
                "answer": state["answer"] + "\nSet DATABASE_URL to check carryover."
            }
        result = policy_graph.invoke({"question": POLICY_QUERY})
        return {"answer": state["answer"] + "\n" + compare(state["balance"], result)}

    def after_employee(state: Request):
        if "balance" in state and CARRY.search(state["question"]):
            return "carryover"
        return "finish"

    def finish(state: Request):
        return {"answer": redact(state["answer"])}

    graph = StateGraph(Request, input_schema=Question, output_schema=Answer)
    graph.add_node("screen", screen)
    graph.add_node("finish", finish)
    graph.add_node("policy", policy)
    graph.add_node("deny", lambda state: {"answer": DENIED})
    graph.add_node("employee", employee)
    graph.add_node("carryover", carryover)
    graph.add_edge(START, "screen")
    graph.add_conditional_edges(
        "screen", route, ["policy", "deny", "employee", "finish"]
    )
    graph.add_conditional_edges("employee", after_employee, ["carryover", "finish"])
    for node in ("policy", "deny", "carryover"):
        graph.add_edge(node, "finish")
    graph.add_edge("finish", END)
    return graph.compile()


def make_assistant():
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        return build_assistant(None)

    client = ollama.Client(timeout=120)
    store = PolicyStore(dsn, client, os.getenv("EMBED_MODEL", "nomic-embed-text"))
    policy = build_graph(store, client, os.getenv("CHAT_MODEL", "llama3"))
    return build_assistant(policy)


def ask(assistant, question: str) -> str:
    try:
        return assistant.invoke({"question": question})["answer"]
    except (ollama.ResponseError, httpx.HTTPError, OSError, ValueError, psycopg.Error):
        return "I couldn't check the policies. Check Ollama and the policy database."
