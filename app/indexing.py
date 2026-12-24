import hashlib
import re
from collections.abc import Sequence
from typing import BinaryIO

from app.chunking import iter_chunks
from app.config import Settings
from app.database import Database, DocumentToStore
from app.errors import ServiceError
from app.schemas import IngestResponse

CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
UNSAFE_NAME_CHARACTERS = re.compile(r'[<>:"|?*\x00-\x1f\x7f-\x9f]')


def ingest_files(
    database: Database, settings: Settings, files: Sequence[tuple[str, BinaryIO]]
) -> IngestResponse:
    if not files:
        raise ServiceError(422, "MISSING_FILES", "Upload at least one file in the files field.")
    if len(files) > settings.max_files_per_request:
        raise ServiceError(413, "TOO_MANY_FILES", "The upload contains too many files.")

    documents = []
    remaining = settings.max_total_upload_bytes
    for client_name, stream in files:
        file_name = client_name.replace("\\", "/").rsplit("/", 1)[-1].strip()
        file_name = UNSAFE_NAME_CHARACTERS.sub("_", file_name)
        if not file_name.lower().endswith(".txt") or len(file_name) <= 4:
            raise ServiceError(415, "UNSUPPORTED_FILE_TYPE", "Only .txt files are supported.")
        file_name = file_name[:-4][:251] + file_name[-4:]

        read_limit = min(settings.max_file_size_bytes, remaining)
        try:
            data = stream.read(read_limit + 1)
        except OSError as exc:
            raise ServiceError(400, "UNREADABLE_FILE", "An uploaded file could not be read.") from exc
        if len(data) > read_limit:
            if read_limit == settings.max_file_size_bytes:
                raise ServiceError(413, "FILE_TOO_LARGE", "An uploaded file exceeds the size limit.")
            raise ServiceError(413, "UPLOAD_TOO_LARGE", "The combined file size exceeds the upload limit.")
        remaining -= len(data)

        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ServiceError(400, "INVALID_UTF8", "Uploaded files must contain valid UTF-8.") from exc
        if CONTROL_CHARACTERS.search(content):
            raise ServiceError(400, "BINARY_FILE", "An uploaded file contains binary control characters.")
        if not content.removeprefix("\ufeff").strip():
            raise ServiceError(400, "EMPTY_DOCUMENT", "Uploaded documents must contain text.")

        documents.append(DocumentToStore(
            file_name=file_name,
            content=content,
            content_hash=hashlib.sha256(data).hexdigest(),
            chunks=iter_chunks(content, settings.chunk_size, settings.chunk_overlap),
        ))

    indexed, duplicates = database.store_batch(documents)
    return IngestResponse(
        documents_indexed=len(indexed),
        chunks_indexed=sum(document.chunk_count for document in indexed),
        duplicates_skipped=len(duplicates),
        documents=indexed,
        duplicates=duplicates,
    )
