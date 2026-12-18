"""Opt in with RAG_TEST_DATABASE_URL pointing at an empty disposable database."""

import os
from dataclasses import replace
from pathlib import Path

import ollama
import psycopg
import pytest

from rag.documents import load
from rag.graph import NO_ANSWER, build_graph
from rag.store import PolicyStore


@pytest.fixture(scope="module")
def store():
    dsn = os.getenv("RAG_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set RAG_TEST_DATABASE_URL for live tests")
    client = ollama.Client(timeout=120)
    store = PolicyStore(dsn, client, "nomic-embed-text")
    policies = load(Path(__file__).resolve().parents[1] / "policies")
    store.replace(policies)
    store.replace(policies)
    with psycopg.connect(dsn) as db:
        assert db.execute("SELECT count(*) FROM rag_policy_chunks").fetchone()[
            0
        ] == len(policies)
    return store


def test_rollback(store):
    before = store.search("VPN setup")
    # Force an INSERT constraint failure after deleting the previous snapshot.
    with pytest.raises(psycopg.errors.NotNullViolation):
        store.replace([replace(before[0], file=None)])
    assert store.search("VPN setup") == before


@pytest.mark.parametrize(
    "question, expected",
    [
        (
            "How many annual leave days can I carry over?",
            ["5 unused", "leave.md", "Carryover"],
        ),
        (
            "How do I set up the company VPN?",
            ["Corporate profile", "vpn.md", "Company VPN setup"],
        ),
        (
            "What is the minimum password length?",
            ["14 characters", "passwords.md", "Password length"],
        ),
        ("What is the parking reimbursement limit?", []),
        ("How many leave days does E102 have left?", []),
    ],
)
def test_policy_question(store, question, expected):
    graph = build_graph(store, store.client, "llama3")
    answer = graph.invoke({"question": question})["answer"]
    print(question, answer, sep="\n")
    if expected:
        assert all(fragment in answer for fragment in expected)
    else:
        assert answer == NO_ANSWER
