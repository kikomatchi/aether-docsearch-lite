import re

import pytest
from fastapi.testclient import TestClient


def test_swagger_page_uses_only_local_assets_and_schema(client: TestClient) -> None:
    response = client.get("/docs")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert set(re.findall(r'(?:src|href)="([^"]+)"', response.text)) == {
        "/docs-assets/swagger-ui-bundle.js",
        "/docs-assets/swagger-ui.css",
        "/docs-assets/favicon-32x32.png",
    }
    assert "url: '/openapi.json'" in response.text
    assert '"validatorUrl": null' in response.text
    assert client.get("/redoc").status_code == 404


@pytest.mark.parametrize(("filename", "media_type", "marker"), [
    ("swagger-ui-bundle.js", "javascript", b"SwaggerUIBundle"),
    ("swagger-ui.css", "text/css", b".swagger-ui"),
    ("favicon-32x32.png", "image/png", b"\x89PNG\r\n\x1a\n"),
])
def test_swagger_assets_are_served(
    client: TestClient, filename: str, media_type: str, marker: bytes,
) -> None:
    response = client.get(f"/docs-assets/{filename}")

    assert response.status_code == 200
    assert media_type in response.headers["content-type"]
    assert marker in response.content


def test_openapi_describes_core_operations_and_multiple_file_upload(client: TestClient) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert {path: set(methods) for path, methods in paths.items()} == {
        "/ingest": {"post"},
        "/search": {"get"},
        "/documents/{document_id}": {"get"},
        "/health": {"get"},
    }
    body = paths["/ingest"]["post"]["requestBody"]
    schema = body["content"]["multipart/form-data"]["schema"]
    assert body["required"] is True
    assert schema["required"] == ["files"]
    assert schema["properties"]["files"] == {
        "type": "array",
        "items": {"type": "string", "format": "binary"},
    }
