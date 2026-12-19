import argparse
import os
from pathlib import Path

import httpx
import ollama
import psycopg
from pypdf.errors import PdfReadError

from .assistant import ask, make_assistant
from .documents import load
from .store import PolicyStore


def main():
    parser = argparse.ArgumentParser(description="HR and IT assistant")
    commands = parser.add_subparsers(required=True, dest="command")
    ingest = commands.add_parser("ingest", help="Replace the policy index")
    ingest.add_argument("directory", type=Path, nargs="?", default=Path("policies"))
    commands.add_parser("ask").add_argument("question")
    args = parser.parse_args()

    if args.command == "ask":
        if not args.question.strip():
            parser.error("Question cannot be blank")
        print(ask(make_assistant(), args.question))
        return

    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        parser.error("Set DATABASE_URL first or run python -m dev.demo")

    client = ollama.Client(timeout=120)
    store = PolicyStore(dsn, client, os.getenv("EMBED_MODEL", "nomic-embed-text"))
    try:
        passages = load(args.directory)
        store.replace(passages)
    except (
        ollama.ResponseError,
        httpx.HTTPError,
        OSError,
        ValueError,
        PdfReadError,
        psycopg.Error,
    ):
        parser.exit(1, "Indexing failed. Check the documents, Ollama and PostgreSQL.\n")
    files = {p.file for p in passages}
    print(f"Indexed {len(passages)} passages from {len(files)} policies.")


if __name__ == "__main__":
    main()
