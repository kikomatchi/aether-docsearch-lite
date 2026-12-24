from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app

FIXTURES = Path(__file__).with_name("fixtures")


def test_bilingual_api_workflow_and_restart(settings: Settings) -> None:
    settings = settings.model_copy(update={"chunk_size": 60, "chunk_overlap": 10})
    expected_text = {path.name: path.read_text(encoding="utf-8") for path in sorted(FIXTURES.glob("*.txt"))}
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").json() == {"status": "healthy", "documents_indexed": 0, "chunks_indexed": 0}
        response = client.post("/ingest", files=[
            ("files", (name, text.encode("utf-8"), "text/plain")) for name, text in expected_text.items()
        ])
        assert response.status_code == 201
        ingest = response.json()
        assert ingest["documents_indexed"] == 2
        assert ingest["chunks_indexed"] > 2
        document_ids = {document["file_name"]: document["document_id"] for document in ingest["documents"]}
        results_before_restart = {}
        for query, name in [("reimbursement", "english.txt"), ("pengajuan cuti", "indonesian.txt")]:
            response = client.get("/search", params={"q": query, "k": 3})
            assert response.status_code == 200
            result = response.json()
            assert result["query"] == query and result["k"] == 3
            assert 1 <= result["count"] == len(result["results"]) <= 3
            for hit in result["results"]:
                assert hit["document_id"] == document_ids[name]
                document = client.get(f"/documents/{hit['document_id']}").json()
                assert document["text"] == expected_text[name]
                assert document["character_count"] == len(document["text"])
                assert document["chunk_count"] > 1
                assert datetime.fromisoformat(document["created_at"]).utcoffset() == timedelta(0)
                assert hit["snippet"] == document["text"][hit["start_offset"]:hit["end_offset"]]
            results_before_restart[query] = result
        assert client.get("/health").json() == {
            "status": "healthy", "documents_indexed": 2, "chunks_indexed": ingest["chunks_indexed"],
        }

    with TestClient(create_app(settings)) as restarted:
        for query, result in results_before_restart.items():
            assert restarted.get("/search", params={"q": query, "k": 3}).json() == result


@pytest.mark.parametrize(("params", "status", "code"), [
    ({}, 422, "MISSING_QUERY"),
    ({"q": ""}, 400, "EMPTY_QUERY"),
    ({"q": " \n "}, 400, "EMPTY_QUERY"),
    ({"q": "*'()-"}, 400, "NO_SEARCH_TERMS"),
    ({"q": "a" * 501}, 400, "QUERY_TOO_LONG"),
    ({"q": " ".join(f"keyword{i}" for i in range(33))}, 400, "TOO_MANY_QUERY_TERMS"),
    ({"q": "cuti", "k": 0}, 422, "INVALID_TOP_K"),
    ({"q": "cuti", "k": 51}, 422, "INVALID_TOP_K"),
    ({"q": "cuti", "k": "bad"}, 422, "INVALID_TOP_K"),
])
def test_query_errors(
    client: TestClient, params: dict[str, str | int], status: int, code: str,
) -> None:
    response = client.get("/search", params=params)
    assert response.status_code == status
    assert set(response.json()) == {"error"}
    error = response.json()["error"]
    assert set(error) == {"code", "message"}
    assert error["code"] == code
    assert error["message"]


@pytest.mark.parametrize(("method", "path", "status", "code"), [
    ("GET", "/documents/unknown", 404, "DOCUMENT_NOT_FOUND"),
    ("POST", "/ingest", 422, "MISSING_FILES"),
    ("GET", "/nonexistent", 404, "HTTP_ERROR"),
    ("POST", "/health", 405, "HTTP_ERROR"),
])
def test_endpoint_errors(client: TestClient, method: str, path: str, status: int, code: str) -> None:
    response = client.request(method, path)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_unavailable_database_uses_safe_503(client: TestClient, settings: Settings) -> None:
    settings.database_path.unlink()
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"error": {"code": "DATABASE_UNAVAILABLE", "message": "The document index is unavailable."}}
    assert not settings.database_path.exists()


def test_health_checks_availability_of_fts_index(client: TestClient) -> None:
    with client.app.state.database.connect() as connection, connection:
        connection.execute("DROP TABLE chunks_fts")
    assert client.get("/health").status_code == 503


def test_runtime_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHUNK_SIZE", "400")
    monkeypatch.setenv("CHUNK_OVERLAP", "80")
    monkeypatch.setenv("DEFAULT_TOP_K", "2")
    monkeypatch.setenv("MAX_TOP_K", "3")
    settings = Settings.from_env()
    assert (settings.chunk_size, settings.chunk_overlap, settings.default_top_k, settings.max_top_k) == (400, 80, 2, 3)
    monkeypatch.setenv("CHUNK_OVERLAP", "400")
    with pytest.raises(ValidationError):
        Settings.from_env()
