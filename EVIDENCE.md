# Verification evidence

Recorded on 24 December 2026 using synthetic test data. Windows ran Python 3.12.13 with SQLite 3.53.1. Docker Engine 29.1.3 and Compose v5.0.0 ran the Linux image with Python 3.12.13, SQLite 3.46.1, and UID 10001.

## Tests

```sh
python -m pytest -q
```

```text
........................................................................                                                    [100%]
72 passed in 1.17s
```

The local command used the project's Python 3.12 virtual environment. The Compose test service used its own image, temporary SQLite databases, and `network_mode: none`.

```sh
docker compose -p docsearch-lite-verify build app test
docker compose -p docsearch-lite-verify run --rm --no-TTY --pull never test
```

```text
........................................................................ [100%]
72 passed in 0.97s
```

## HTTP requests against the Compose application

The verification project started with a fresh named volume via `docker compose -p docsearch-lite-verify up --no-build --pull never --wait --wait-timeout 35`. The commands below show the curl requests and the captured status and response body.

### Empty index

```sh
curl http://localhost:8000/health
```

```text
HTTP 200
{"status":"healthy","documents_indexed":0,"chunks_indexed":0}
```

### Batch upload

```sh
curl -X POST http://localhost:8000/ingest \
  -F "files=@tests/fixtures/english.txt" \
  -F "files=@tests/fixtures/indonesian.txt"
```

```text
HTTP 201
{"documents_indexed":2,"chunks_indexed":2,"duplicates_skipped":0,"documents":[{"document_id":"41615246dda84fc2aff54c850a6da0f5","file_name":"english.txt","chunk_count":1},{"document_id":"02e5c3bf8a60441ea81d417520325eda","file_name":"indonesian.txt","chunk_count":1}],"duplicates":[]}
```

### English search

```sh
curl "http://localhost:8000/search?q=reimbursement&k=1"
```

```text
HTTP 200
{"query":"reimbursement","k":1,"count":1,"results":[{"chunk_id":1,"document_id":"41615246dda84fc2aff54c850a6da0f5","file_name":"english.txt","snippet":"Travel reimbursement covers rail tickets for approved team workshops. Submit receipts within ten days of returning.","score":1e-6,"start_offset":0,"end_offset":115}]}
```

### Bahasa Indonesia search

```sh
curl "http://localhost:8000/search?q=pengajuan%20cuti&k=5"
```

```text
HTTP 200
{"query":"pengajuan cuti","k":5,"count":1,"results":[{"chunk_id":2,"document_id":"02e5c3bf8a60441ea81d417520325eda","file_name":"indonesian.txt","snippet":"Pengajuan cuti tahunan dilakukan melalui portal internal. Lampirkan rencana serah terima tugas sebelum mengirim pengajuan cuti.","score":2.75e-6,"start_offset":0,"end_offset":127}]}
```

### Full document retrieval

```sh
curl http://localhost:8000/documents/02e5c3bf8a60441ea81d417520325eda
```

```text
HTTP 200
{"document_id":"02e5c3bf8a60441ea81d417520325eda","file_name":"indonesian.txt","chunk_count":1,"character_count":128,"created_at":"2026-12-24T05:05:13.385173Z","text":"Pengajuan cuti tahunan dilakukan melalui portal internal. Lampirkan rencana serah terima tugas sebelum mengirim pengajuan cuti.\n"}
```

The search snippet exactly matched the full text sliced with the returned offsets. The full text retained its trailing newline.

### Populated index

```sh
curl http://localhost:8000/health
```

```text
HTTP 200
{"status":"healthy","documents_indexed":2,"chunks_indexed":2}
```

### Invalid query

```sh
curl -i "http://localhost:8000/search?q=%2A%21"
```

```text
HTTP 400
{"error":{"code":"NO_SEARCH_TERMS","message":"Search query must contain a searchable term."}}
```

## Persistence

```sh
docker compose -p docsearch-lite-verify up --no-build --pull never --force-recreate --wait --wait-timeout 35
```

Docker assigned a different container ID and reported the replacement healthy. The verification script repeated the Indonesian search and document retrieval against the existing volume and asserted equality of both decoded responses, including the document and chunk IDs, score, offsets, and original text.

## Offline runtime

```sh
docker run -d --name docsearch-lite-offline-verify --network none --pull never docsearch-lite-verify-app
```

A Python script invoked through `docker exec -i docsearch-lite-offline-verify python -u -` called the running Uvicorn server over `127.0.0.1:8000`. The script checked result IDs, health counts, and the snippet offset invariant. Docker inspect confirmed the network mode and health state.

```text
200 /health {"status": "healthy", "documents_indexed": 0, "chunks_indexed": 0}
201 /ingest {"documents_indexed": 1, "chunks_indexed": 1, "duplicates_skipped": 0, "documents": [{"document_id": "678e19d4ca5541e28bf743d64b7fe6d3", "file_name": "offline.txt", "chunk_count": 1}], "duplicates": []}
200 /search?q=pengajuan+cuti&k=1 {"query": "pengajuan cuti", "k": 1, "count": 1, "results": [{"chunk_id": 1, "document_id": "678e19d4ca5541e28bf743d64b7fe6d3", "file_name": "offline.txt", "snippet": "Pengajuan cuti without internet.", "score": 2e-06, "start_offset": 0, "end_offset": 32}]}
200 /documents/678e19d4ca5541e28bf743d64b7fe6d3 {"document_id": "678e19d4ca5541e28bf743d64b7fe6d3", "file_name": "offline.txt", "chunk_count": 1, "character_count": 32, "created_at": "2026-12-24T05:05:13.609326Z", "text": "Pengajuan cuti without internet."}
200 /health {"status": "healthy", "documents_indexed": 1, "chunks_indexed": 1}
network=none health=healthy
```

The GitHub Actions workflow was prepared locally. No hosted workflow run was verified.

## Follow-up verification after the chunk-boundary fix

The local Python 3.12 test suite was rerun after the word-aligned overlap fix and addition of six demonstration documents.

```sh
python -m pytest -q -p no:cacheprovider
```

```text
77 passed in 1.17s
```

An in-process FastAPI TestClient check used a temporary SQLite database, uploaded all six files from `sample_documents/`, queried the actual FTS5 index, verified full document text and snippet offsets, repeated ingestion, and restarted the application.

```text
Initial health: {'status': 'healthy', 'documents_indexed': 0, 'chunks_indexed': 0}
Ingest: 201 6 documents, 7 chunks
annual leave request -> annual_leave_policy.txt
receipt reimbursement -> travel_reimbursement_policy.txt
remote work arrangements -> remote_work_guidelines.txt
pengajuan cuti tahunan -> kebijakan_cuti_tahunan.txt
keamanan informasi -> panduan_keamanan_informasi.txt
pengajuan lembur -> prosedur_pengajuan_lembur.txt
Repeat ingest: 200 6 duplicates
Final health: {'status': 'healthy', 'documents_indexed': 6, 'chunks_indexed': 7}
Restart retrieval: identical results for all six queries
Sample corpus verified with a temporary database
```

Each listed result was ranked first for its respective query. All returned snippets matched slices of their original source text. The earlier Docker and no-network results apply to the version before the chunk-boundary fix. The updated revision has not yet been reverified in Docker or against a hosted CI run in this review.
