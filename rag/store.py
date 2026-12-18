"""A single policy snapshot, replaced atomically after successful embedding."""

from collections.abc import Sequence

import psycopg
from ollama import Client
from pgvector import Vector
from pgvector.psycopg import register_vector

from .documents import Passage


class PolicyStore:
    def __init__(self, dsn: str, client: Client, model: str):
        self.dsn = dsn
        self.client = client
        self.model = model

    def embed(self, texts: list[str], *, query: bool = False) -> list[Vector]:
        prefix = ""
        if self.model.split(":")[0] == "nomic-embed-text":
            prefix = "search_query: " if query else "search_document: "
        result = self.client.embed(
            model=self.model, input=[prefix + text for text in texts], truncate=False
        )
        if len(result.embeddings) != len(texts):
            raise ValueError("Ollama returned an incomplete embedding batch")
        return [Vector(row) for row in result.embeddings]

    def replace(self, passages: Sequence[Passage]) -> None:
        if not passages:
            raise ValueError("Refusing to index an empty corpus")
        rows = []
        for start in range(0, len(passages), 16):
            batch = passages[start : start + 16]
            vectors = self.embed([p.searchable for p in batch])
            for p, vector in zip(batch, vectors, strict=True):
                rows.append(
                    (p.file, p.title, p.section, p.page, p.text, self.model, vector)
                )

        with psycopg.connect(self.dsn, prepare_threshold=None) as db:
            db.execute("CREATE EXTENSION IF NOT EXISTS vector")
            register_vector(db)
            db.execute("""
                CREATE TABLE IF NOT EXISTS rag_policy_chunks (
                    filename text NOT NULL, title text NOT NULL,
                    section text NOT NULL, page_number integer,
                    passage text NOT NULL, model text NOT NULL,
                    embedding vector NOT NULL
                )
            """)
            db.execute("LOCK TABLE rag_policy_chunks IN EXCLUSIVE MODE")
            db.execute("DELETE FROM rag_policy_chunks")
            with db.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO rag_policy_chunks
                    (filename, title, section, page_number, passage, model, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                    rows,
                )

    def search(self, question: str, top_k: int = 3) -> list[Passage]:
        vector = self.embed([question], query=True)[0]
        with psycopg.connect(self.dsn, prepare_threshold=None) as db:
            if not db.execute("SELECT to_regclass('rag_policy_chunks')").fetchone()[0]:
                raise ValueError("Run ingest before asking a question")
            register_vector(db)
            rows = db.execute(
                """
                SELECT filename, title, section, page_number, passage
                FROM rag_policy_chunks WHERE model = %s
                ORDER BY embedding <=> %s, filename, page_number, passage LIMIT %s
            """,
                (self.model, vector, top_k),
            ).fetchall()
        if not rows:
            raise ValueError("Run ingest using the configured embedding model")
        return [Passage(*row) for row in rows]
