import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.chunking import Chunk
from app.schemas import DocumentResponse, HealthResponse, IndexedDocument, SearchResult

SCHEMA = """
BEGIN;
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY NOT NULL,
    file_name TEXT NOT NULL,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL UNIQUE,
    character_count INTEGER NOT NULL CHECK (character_count > 0),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
    content TEXT NOT NULL,
    start_offset INTEGER NOT NULL CHECK (start_offset >= 0),
    end_offset INTEGER NOT NULL CHECK (end_offset > start_offset),
    CHECK (length(content) = end_offset - start_offset),
    UNIQUE (document_id, chunk_index)
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(content, tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS chunks_insert AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, content) VALUES (new.id, new.content);
END;
CREATE TRIGGER IF NOT EXISTS chunks_delete AFTER DELETE ON chunks BEGIN
    DELETE FROM chunks_fts WHERE rowid = old.id;
END;
CREATE TRIGGER IF NOT EXISTS chunks_update AFTER UPDATE OF id, content ON chunks BEGIN
    DELETE FROM chunks_fts WHERE rowid = old.id;
    INSERT INTO chunks_fts(rowid, content) VALUES (new.id, new.content);
END;
COMMIT;
"""


@dataclass(frozen=True)
class DocumentToStore:
    file_name: str
    content: str
    content_hash: str
    chunks: Iterable[Chunk]


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path.resolve()

    @contextmanager
    def connect(self, *, create: bool = False) -> Iterator[sqlite3.Connection]:
        mode = "rwc" if create else "rw"
        connection = sqlite3.connect(f"{self.path.as_uri()}?mode={mode}", uri=True)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect(create=True) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)

    def store_batch(
        self, documents: Iterable[DocumentToStore]
    ) -> tuple[list[IndexedDocument], list[IndexedDocument]]:
        indexed = []
        duplicates = []
        with self.connect() as connection, connection:
            for document in documents:
                document_id = uuid4().hex
                inserted = connection.execute(
                    """
                    INSERT INTO documents (id, file_name, content, content_hash, character_count, created_at)
                    VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(content_hash) DO NOTHING
                    """,
                    (document_id, document.file_name, document.content, document.content_hash,
                     len(document.content), datetime.now(UTC).isoformat()),
                )
                if inserted.rowcount == 0:
                    existing = connection.execute(
                        """
                        SELECT d.id AS document_id, d.file_name, COUNT(c.id) AS chunk_count
                        FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
                        WHERE d.content_hash = ? GROUP BY d.id
                        """,
                        (document.content_hash,),
                    ).fetchone()
                    duplicates.append(IndexedDocument.model_validate(dict(existing)))
                    continue

                inserted_chunks = connection.executemany(
                    """
                    INSERT INTO chunks (document_id, chunk_index, content, start_offset, end_offset)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        (document_id, index, chunk.text, chunk.start_offset, chunk.end_offset)
                        for index, chunk in enumerate(document.chunks)
                    ),
                )
                indexed.append(IndexedDocument(
                    document_id=document_id, file_name=document.file_name,
                    chunk_count=inserted_chunks.rowcount,
                ))
        return indexed, duplicates

    def get_document(self, document_id: str) -> DocumentResponse | None:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT d.id AS document_id, d.file_name, d.character_count,
                       d.created_at, d.content AS text,
                       (SELECT COUNT(*) FROM chunks WHERE document_id = d.id) AS chunk_count
                FROM documents d WHERE d.id = ?
                """,
                (document_id,),
            ).fetchone()
        return DocumentResponse.model_validate(dict(row)) if row is not None else None

    def health(self) -> HealthResponse:
        with self.connect() as connection:
            connection.execute(
                "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ? LIMIT 1",
                ("healthprobe",),
            ).fetchone()
            counts = connection.execute(
                """
                SELECT (SELECT COUNT(*) FROM documents) AS documents_indexed,
                       (SELECT COUNT(*) FROM chunks_fts) AS chunks_indexed
                """
            ).fetchone()
        return HealthResponse.model_validate(dict(counts))


def tokenize_query(connection: sqlite3.Connection, query: str) -> list[str]:
    # Temporary tables provide the same tokenizer as the index, even on an empty database.
    connection.execute("CREATE VIRTUAL TABLE temp.query_input USING fts5(content, tokenize='unicode61')")
    connection.execute("CREATE VIRTUAL TABLE temp.query_vocab USING fts5vocab(query_input, 'instance')")
    connection.execute("INSERT INTO temp.query_input(content) VALUES (?)", (query,))
    return [
        row["term"] for row in connection.execute(
            "SELECT term FROM temp.query_vocab GROUP BY term ORDER BY MIN(offset)"
        )
    ]


def rank_chunks(connection: sqlite3.Connection, match: str, k: int) -> list[SearchResult]:
    rows = connection.execute(
        """
        SELECT c.id AS chunk_id, c.document_id, d.file_name, c.content AS snippet,
               -bm25(chunks_fts) AS score, c.start_offset, c.end_offset
        FROM chunks_fts
        JOIN chunks c ON c.id = chunks_fts.rowid
        JOIN documents d ON d.id = c.document_id
        WHERE chunks_fts MATCH ?
        ORDER BY score DESC, c.id ASC
        LIMIT ?
        """,
        (match, k),
    )
    return [SearchResult.model_validate(dict(row)) for row in rows]
