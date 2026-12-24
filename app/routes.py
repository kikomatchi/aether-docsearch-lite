from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.config import Settings
from app.errors import ServiceError
from app.indexing import ingest_files
from app.schemas import DocumentResponse, HealthResponse, IngestResponse, SearchResponse
from app.search import search

router = APIRouter()
MULTIPART_OVERHEAD_BYTES = 64 * 1024


class MultipartBodyTooLarge(MultiPartException):
    """Raised by the multipart stream when the complete HTTP body exceeds its budget."""


class UploadParser(MultiPartParser):
    def __init__(self, request: Request, settings: Settings) -> None:
        self.limit = settings.max_total_upload_bytes + MULTIPART_OVERHEAD_BYTES
        self.complete = False
        super().__init__(
            request.headers, self.bounded_stream(request),
            max_files=settings.max_files_per_request, max_fields=0,
        )

    def on_end(self) -> None:
        self.complete = True

    async def bounded_stream(self, request: Request) -> AsyncIterator[bytes]:
        received = 0
        async for block in request.stream():
            received += len(block)
            if received > self.limit:
                raise MultipartBodyTooLarge("Multipart request body exceeds its size limit.")
            yield block
        # python-multipart may finalize a truncated body without raising.
        if not self.complete:
            raise MultiPartException("Missing closing multipart boundary.")


@router.post(
    "/ingest",
    status_code=201,
    description=(
        "Upload one or more UTF-8 .txt files. Add one item per file in the files array. "
        "The batch is validated before indexing, and exact byte duplicates reuse their stored IDs."
    ),
    responses={200: {"model": IngestResponse, "description": "All files were duplicates"}},
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["files"],
                        "properties": {
                            "files": {"type": "array", "items": {"type": "string", "format": "binary"}},
                        },
                    }
                }
            },
        }
    },
)
async def ingest(request: Request, response: Response) -> IngestResponse:
    settings = request.app.state.settings
    content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if not content_type:
        raise ServiceError(422, "MISSING_FILES", "Upload at least one file in the files field.")
    if content_type != "multipart/form-data":
        raise ServiceError(415, "INVALID_MEDIA_TYPE", "Use multipart/form-data with a files field.")

    try:
        form = await UploadParser(request, settings).parse()
    except MultipartBodyTooLarge as exc:
        raise ServiceError(413, "UPLOAD_TOO_LARGE", "The multipart body exceeds the upload limit.") from exc
    except MultiPartException as exc:
        if exc.message.startswith("Too many files."):
            raise ServiceError(413, "TOO_MANY_FILES", "The upload contains too many files.") from exc
        raise ServiceError(400, "INVALID_MULTIPART", "The multipart upload could not be read.") from exc
    except OSError as exc:
        raise ServiceError(400, "UNREADABLE_FILE", "An uploaded file could not be read.") from exc

    try:
        files = []
        for name, value in form.multi_items():
            if name != "files" or not isinstance(value, UploadFile):
                raise ServiceError(422, "INVALID_FILE_FIELD", "Upload each file in the files field.")
            files.append((value.filename or "", value.file))
        result = await run_in_threadpool(ingest_files, request.app.state.database, settings, files)
    finally:
        await form.close()

    if result.documents_indexed == 0:
        response.status_code = 200
    return result


@router.get(
    "/search",
    description="Return matching chunks in descending BM25 relevance with source character offsets.",
)
def search_chunks(
    request: Request,
    q: Annotated[str, Query(description="Match any of the search terms.", examples=["pengajuan cuti"])],
    k: Annotated[
        int | None,
        Query(ge=1, le=50, description="Maximum results. Omit to use the configured default.", examples=[5]),
    ] = None,
) -> SearchResponse:
    return search(request.app.state.database, request.app.state.settings, q, k)


@router.get(
    "/documents/{document_id}",
    description="Retrieve the original text and metadata using a document ID from ingestion or search.",
)
def get_document(request: Request, document_id: str) -> DocumentResponse:
    document = request.app.state.database.get_document(document_id)
    if document is None:
        raise ServiceError(404, "DOCUMENT_NOT_FOUND", "The requested document was not found.")
    return document


@router.get("/health", description="Check index availability and see the current document and chunk counts.")
def health(request: Request) -> HealthResponse:
    return request.app.state.database.health()
