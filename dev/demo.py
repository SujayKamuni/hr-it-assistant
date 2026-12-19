"""Disposable native PostgreSQL + pgvector demo. Run from the repo root."""

import argparse
import os
import secrets
import socket
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import pgserver
import psycopg
from psycopg import sql


@contextmanager
def database():
    """Provision an isolated cluster with random passwords and no system service."""
    with TemporaryDirectory(prefix="hr-demo-") as tmp:
        data = Path(tmp) / "data"
        admin = secrets.token_urlsafe(24)
        password = secrets.token_urlsafe(24)
        pwfile = Path(tmp) / "initpw"
        pwfile.write_text(admin, encoding="ascii")
        pgserver.initdb(
            [
                "-U",
                "postgres",
                "-A",
                "scram-sha-256",
                f"--pwfile={pwfile}",
                "-E",
                "UTF8",
                "--no-locale",
            ],
            pgdata=data,
        )
        pwfile.unlink()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        pgserver.pg_ctl(
            [
                "start",
                "-w",
                "-l",
                str(Path(tmp) / "postgres.log"),
                "-o",
                f"-h 127.0.0.1 -p {port}",
            ],
            pgdata=data,
        )
        try:
            host = f"127.0.0.1:{port}/postgres"
            owner = f"postgresql://postgres:{admin}@{host}"
            employee = f"postgresql://hr_e102:{password}@{host}"
            with psycopg.connect(owner) as db:
                db.execute(Path("hr/demo.sql").read_text(encoding="utf-8"))
                db.execute(
                    sql.SQL("ALTER ROLE hr_e102 PASSWORD {}").format(
                        sql.Literal(password)
                    )
                )
            yield owner, employee
        finally:
            pgserver.pg_ctl(["stop", "-m", "fast", "-w"], pgdata=data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--test", action="store_true", help="Run all tests")
    mode.add_argument("--ui", action="store_true", help="Start the Streamlit app")
    args = parser.parse_args()
    with database() as (owner, employee):
        os.environ.update(DATABASE_URL=owner, EMPLOYEE_DATABASE_URL=employee)
        if args.test:
            os.environ.update(
                RAG_TEST_DATABASE_URL=owner, HR_TEST_DATABASE_URL=employee
            )
            return subprocess.call([sys.executable, "-m", "pytest", "-q", "-s"])
        subprocess.run([sys.executable, "-m", "rag", "ingest"], check=True)
        # Drop setup privileges before handing the session to the assistant.
        with psycopg.connect(owner) as db:
            db.execute("GRANT SELECT ON public.rag_policy_chunks TO hr_e102")
        os.environ["DATABASE_URL"] = employee
        if args.ui:
            return subprocess.call([sys.executable, "-m", "streamlit", "run", "app.py"])

        from rag.assistant import ask, make_assistant

        assistant = make_assistant()
        print("Signed in as E102 (fictional). Enter a question or press Enter to exit.")
        while question := input("> ").strip():
            print(ask(assistant, question))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        pass
