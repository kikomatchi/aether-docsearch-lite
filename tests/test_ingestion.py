import sqlite3
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database import Database
from app.errors import ServiceError
from app.indexing import ingest_files
from app.main import create_app


def test_single_file_sanitizes_name_and_preserves_original_text(client: TestClient) -> None:
    text = "\ufeff  Cuti.\r\nMañana ☕\n  "
    response = client.post("/ingest", files={"files": ("../../private/leave.TXT", text.encode(), "text/plain")})
    assert response.status_code == 201
    payload = response.json()
    document = payload["documents"][0]
    assert (payload["documents_indexed"], payload["chunks_indexed"], payload["duplicates_skipped"]) == (1, 1, 0)
    assert document["file_name"] == "leave.TXT"
    retrieved = client.get("/documents/" + document["document_id"]).json()
    assert retrieved["text"] == text
    assert retrieved["character_count"] == len(text)


def test_duplicates_within_and_across_batches(client: TestClient) -> None:
    uploads = [
        ("files", ("first.txt", b"same content", "text/plain")),
        ("files", ("copy.txt", b"same content", "text/plain")),
        ("files", ("first.txt", b"different content", "text/plain")),
    ]
    first_response = client.post("/ingest", files=uploads)
    assert first_response.status_code == 201
    first = first_response.json()
    assert first["documents_indexed"] == first["chunks_indexed"] == 2
    assert first["duplicates_skipped"] == 1
    assert first["duplicates"] == first["documents"][:1]
    duplicate_response = client.post("/ingest", files=uploads[1:])
    assert duplicate_response.status_code == 200
    assert duplicate_response.json() == {
        "documents_indexed": 0,
        "chunks_indexed": 0,
        "duplicates_skipped": 2,
        "documents": [],
        "duplicates": first["documents"],
    }


@pytest.mark.parametrize(("file_name", "data", "status", "code"), [
    ("empty.txt", b"", 400, "EMPTY_DOCUMENT"),
    ("whitespace.txt", b"  \r\n \t", 400, "EMPTY_DOCUMENT"),
    ("empty-bom.txt", b"\xef\xbb\xbf", 400, "EMPTY_DOCUMENT"),
    ("image.png", b"hello", 415, "UNSUPPORTED_FILE_TYPE"),
    ("bad.txt", b"\xff", 400, "INVALID_UTF8"),
    ("binary.txt", b"hello\x00there", 400, "BINARY_FILE"),
])
def test_invalid_file_rejects_entire_batch(
    client: TestClient, file_name: str, data: bytes, status: int, code: str,
) -> None:
    response = client.post("/ingest", files=[
        ("files", ("valid.txt", b"Valid text", "text/plain")),
        ("files", (file_name, data, "text/plain")),
    ])
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert client.get("/health").json() == {"status": "healthy", "documents_indexed": 0, "chunks_indexed": 0}


@pytest.mark.parametrize(("payloads", "code"), [
    ([b"x" * 9], "FILE_TOO_LARGE"),
    ([b"x" * 8, b"y" * 5], "UPLOAD_TOO_LARGE"),
    ([b"x", b"y", b"z"], "TOO_MANY_FILES"),
    ([b"x" * 70_000], "UPLOAD_TOO_LARGE"),
])
def test_upload_limits(settings: Settings, payloads: list[bytes], code: str) -> None:
    limited = settings.model_copy(update={
        "max_file_size_bytes": 8,
        "max_total_upload_bytes": 12,
        "max_files_per_request": 2,
    })
    files = [("files", (f"{i}.txt", data, "text/plain")) for i, data in enumerate(payloads)]
    with TestClient(create_app(limited)) as client:
        response = client.post("/ingest", files=files)
        assert response.status_code == 413
        assert response.json()["error"]["code"] == code
        assert client.get("/health").json()["documents_indexed"] == 0


def test_truncated_multipart_does_not_index_first_complete_file(client: TestClient) -> None:
    body = (
        b'--test\r\nContent-Disposition: form-data; name="files"; filename="one.txt"\r\n\r\n'
        b'first file\r\n--test\r\nContent-Disposition: form-data; name="files"; filename="two.txt"\r\n\r\n'
        b'partial second file'
    )
    response = client.post("/ingest", content=body, headers={"content-type": "multipart/form-data; boundary=test"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_MULTIPART"
    assert client.get("/health").json()["documents_indexed"] == 0


def test_unreadable_stream(database: Database, settings: Settings) -> None:
    class BrokenStream(BytesIO):
        def read(self, size: int = -1) -> bytes:
            raise OSError("imitation system error")

    with pytest.raises(ServiceError) as error:
        ingest_files(database, settings, [("broken.txt", BrokenStream())])
    assert error.value.code == "UNREADABLE_FILE"


def test_sqlite_failure_rolls_back_index_and_documents(database: Database, settings: Settings) -> None:
    with database.connect() as connection, connection:
        connection.execute("""
            CREATE TRIGGER reject_chunk BEFORE INSERT ON chunks
            WHEN new.content = 'reject me'
            BEGIN SELECT RAISE(ABORT, 'test constraint'); END
        """)
    with pytest.raises(sqlite3.IntegrityError):
        ingest_files(database, settings, [
            ("good.txt", BytesIO(b"regular content")),
            ("reject.txt", BytesIO(b"reject me")),
        ])
    with database.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0
    assert database.health().documents_indexed == database.health().chunks_indexed == 0


def test_concurrent_exact_duplicates_share_one_index_entry(database: Database, settings: Settings) -> None:
    def upload(index: int) -> tuple[int, str]:
        result = ingest_files(database, settings, [(f"{index}.txt", BytesIO(b"same bytes"))])
        document = (result.documents or result.duplicates)[0]
        return result.documents_indexed, document.document_id

    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(upload, range(8)))
    assert sum(created for created, _ in results) == 1
    assert len({document_id for _, document_id in results}) == 1
    assert database.health().documents_indexed == database.health().chunks_indexed == 1
