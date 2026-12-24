from datetime import datetime

from pydantic import BaseModel


class IndexedDocument(BaseModel):
    document_id: str
    file_name: str
    chunk_count: int


class IngestResponse(BaseModel):
    documents_indexed: int
    chunks_indexed: int
    duplicates_skipped: int
    documents: list[IndexedDocument]
    duplicates: list[IndexedDocument]


class DocumentResponse(IndexedDocument):
    character_count: int
    created_at: datetime
    text: str


class HealthResponse(BaseModel):
    status: str = "healthy"
    documents_indexed: int
    chunks_indexed: int


class SearchResult(BaseModel):
    chunk_id: int
    document_id: str
    file_name: str
    snippet: str
    score: float
    start_offset: int
    end_offset: int


class SearchResponse(BaseModel):
    query: str
    k: int
    count: int
    results: list[SearchResult]
