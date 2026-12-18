"""Run with python -m rag ingest or python -m rag ask "question"."""

import argparse
import os
from pathlib import Path

import httpx
import ollama
import psycopg
from pypdf.errors import PdfReadError

from .documents import load
from .graph import build_graph
from .store import PolicyStore


def main():
    parser = argparse.ArgumentParser(description="Local HR and IT policy search")
    commands = parser.add_subparsers(required=True, dest="command")
    ingest = commands.add_parser("ingest", help="Replace the entire policy index")
    ingest.add_argument("directory", type=Path, nargs="?", default=Path("policies"))
    ask = commands.add_parser("ask", help="Find an answer with sources")
    ask.add_argument("question")
    args = parser.parse_args()
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        parser.error("Set DATABASE_URL first. See README.md for local setup.")
    client = ollama.Client(timeout=120)
    store = PolicyStore(dsn, client, os.getenv("EMBED_MODEL", "nomic-embed-text"))
    try:
        if args.command == "ingest":
            passages = load(args.directory)
            store.replace(passages)
            print(
                f"Indexed {len(passages)} passages from {len({p.file for p in passages})} policies."
            )
        else:
            question = args.question.strip()
            if not question:
                parser.error("Question cannot be blank")
            graph = build_graph(store, client, os.getenv("CHAT_MODEL", "llama3"))
            print(graph.invoke({"question": question})["answer"])
    except (
        ollama.ResponseError,
        httpx.HTTPError,
        OSError,
        ValueError,
        PdfReadError,
    ) as exc:
        parser.exit(1, f"Policy assistant error: {exc}\n")
    except psycopg.Error as exc:
        parser.exit(
            1,
            f"Database error: {exc.diag.message_primary or 'Check DATABASE_URL and server availability.'}\n",
        )


if __name__ == "__main__":
    main()
