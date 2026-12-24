# DocSearch Lite

DocSearch Lite is an offline HTTP API for searching UTF-8 text documents in English and Bahasa Indonesia. It supports batch uploads, BM25-ranked chunks with source offsets, full document retrieval, and index health checks.

## Run with Docker

Use Docker Engine and Docker Compose v2 or later. Build and start the service from the repository root.

```sh
docker compose up --build
```

Open [Swagger UI](http://localhost:8000/docs) when the service is ready. After the build, start the cached image offline with `docker compose up --no-build --pull never`. The named volume `docsearch-data` retains the SQLite database across container replacement and a normal `docker compose down`.

## Browser demo

1. Open [http://localhost:8000/docs](http://localhost:8000/docs). Expand `GET /health`, select **Try it out**, then **Execute** to see the current index totals.
2. Expand `POST /ingest` and select **Try it out**. Choose `sample_documents/annual_leave_policy.txt` in the first file picker. Select **Add string item** and choose `sample_documents/kebijakan_cuti_tahunan.txt` in the second picker. Select **Execute** to upload both files in one request. A fresh database returns HTTP 201 with two documents and two chunks. Repeating the upload returns HTTP 200 and lists the existing IDs under `duplicates`.
3. Expand `GET /search` and select **Try it out**. Enter `pengajuan cuti tahunan` for `q` and `3` for `k`, then select **Execute**. In the demo corpus, `kebijakan_cuti_tahunan.txt` ranks first. Try `annual leave request` for an English query.
4. Copy the `document_id` from a search hit into `GET /documents/{document_id}`. Select **Execute** to retrieve the original text and verify that `text[start_offset:end_offset]` matches the snippet. Run `GET /health` again to see the updated counts.

The [sample guide](sample_documents/README.md) lists all six fictional documents and example queries. See [AI_USAGE.md](docs/AI_USAGE.md) for their provenance.

## Run locally

Use Python 3.12 with SQLite FTS5 support. Create and activate a virtual environment, then install dependencies.

```sh
python -m venv .venv
# POSIX
source .venv/bin/activate
# Windows PowerShell
# .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --no-access-log
```

Check the local SQLite build with the following command.

```sh
python -c "import sqlite3; c=sqlite3.connect(':memory:'); c.execute('CREATE VIRTUAL TABLE probe USING fts5(content)'); print(sqlite3.sqlite_version)"
```

## Run the tests

Run `python -m pytest -q` in the Python virtual environment. To run the suite in Docker, build the test image and run the test service.

```sh
docker compose build test
docker compose run --rm test
```

The Docker test service runs with networking disabled and uses temporary SQLite databases. The Swagger UI verification recorded 82 passing tests locally and in Docker, plus a two-file browser demo with zero external page requests. [Verification evidence](docs/EVIDENCE.md#offline-swagger-ui-verification)

## API

| Method and path | Result |
| --- | --- |
| `GET /health` | Index availability and actual document and indexed chunk counts |
| `POST /ingest` | Upload one or more parts named `files` and return counts and document IDs |
| `GET /search?q=pengajuan%20cuti&k=5` | Up to `k` matching chunks with filenames, full chunk snippets, scores, and offsets |
| `GET /documents/{document_id}` | Full original text, filename, character and chunk counts, and UTC creation timestamp |
| `GET /docs` | Offline interactive Swagger UI |
| `GET /openapi.json` | Local OpenAPI schema |

### Command-line demo

These requests use the same two files as the browser demo. In Windows PowerShell, use `curl.exe` and enter the upload command on one line. Replace `<id>` with the returned document ID.

```sh
curl http://localhost:8000/health
curl -X POST http://localhost:8000/ingest \
  -F "files=@sample_documents/annual_leave_policy.txt" \
  -F "files=@sample_documents/kebijakan_cuti_tahunan.txt"
curl "http://localhost:8000/search?q=pengajuan%20cuti%20tahunan&k=3"
curl "http://localhost:8000/documents/<id>"
```

Health reports two documents and two chunks after a fresh import of both samples.

```json
{"status":"healthy","documents_indexed":2,"chunks_indexed":2}
```

New documents produce HTTP 201. When all files already exist, the service returns HTTP 200 with zero new counts and lists the existing IDs under `duplicates`. A mixed batch reports fresh files in `documents` and skipped files in `duplicates`. The first stored filename remains the display name for identical bytes, and changed bytes create a new document even when a filename is reused. Search misses return HTTP 200 with an empty `results` array.

Errors use `{"error":{"code":"NO_SEARCH_TERMS","message":"Search query must contain a searchable term."}}`. Content errors use 400, unknown documents 404, size or file count violations 413, unsupported types 415, missing required parameters or invalid `k` 422, and unavailable storage 503. See [EVIDENCE.md](docs/EVIDENCE.md) for recorded responses from all four endpoints.

## Project documentation

- [AI usage and contribution](docs/AI_USAGE.md)
- [Verification evidence](docs/EVIDENCE.md)
- [Pull request description](docs/PR_DESCRIPTION.md)

## Architecture and decisions

- **HTTP and ingestion.** FastAPI handles HTTP validation, typed responses, and OpenAPI with little setup. Uploads accept UTF-8 `.txt` files and reject empty text, invalid UTF-8, and binary control characters. Multipart files spool to memory or disk. The request stream has a hard ceiling of the aggregate file limit plus 64 KiB for multipart overhead, and file reads enforce per-file and aggregate byte limits. Filenames are sanitized display labels. Each validated batch commits atomically. A unique SHA-256 digest detects exact byte duplicates, while a stored UUID serves as the document identifier.
- **Chunking.** An 800-character window typically holds several sentences, with a target overlap of 120 characters for nearby context. The splitter prefers paragraph, sentence, then whitespace breaks in the latter half of the window. It can use an earlier whitespace boundary to keep a word whole. A whitespace-delimited run longer than the window can still be split at the size limit. If the target overlap begins mid-word, the next chunk advances to a whitespace boundary within the covered text when one exists. This can shorten or eliminate overlap. Snippets trim surrounding whitespace and retain zero-based, end-exclusive offsets into the original Unicode string. Thus `text[start_offset:end_offset] == snippet`, including for multibyte characters and CRLF source documents.
- **Storage.** SQLite provides persistence and transactions in a local file. The `documents` table stores original text and metadata, and `chunks` holds the slices with foreign keys and ordinal positions. Triggers insert, update, or delete matching rows in the contentful `chunks_fts` index in the same transaction. Each operation opens and closes its own connection. Write-ahead logging lets readers work while one writer holds the write lock. Concurrent writers serialize, subject to SQLite's connection timeout.
- **Retrieval.** FTS5 provides an inverted index and native BM25 ranking using SQLite. Both index and query use `unicode61` for Unicode case handling, token boundaries, and Latin diacritic folding. The service tokenizes bounded queries in temporary FTS5 tables, deduplicates terms, quotes them as literals, and joins them with OR. Parameter binding separates the resulting expression from SQL. English and Indonesian share this pipeline. Keeping stopwords and omitting stemming keeps behavior predictable for both languages and avoids language-specific dependencies.
- **BM25.** Each matching term contributes to a chunk's relevance. Repeating a term increases its contribution with diminishing returns, rarer terms usually contribute more through inverse document frequency, and length normalization reduces the advantage of long chunks. SQLite returns lower native BM25 values for better matches. The API negates those values, so larger returned scores rank higher, with ascending chunk ID for ties. Scores express relative relevance within the current corpus.
- **Offline runtime.** Installation and image builds can use the network. The running service uses Python, installed libraries, the local SQLite file, and the checked-in Swagger UI assets. The Docker API binds to the host loopback interface for use in a trusted local environment.
- **Swagger UI assets.** FastAPI serves the local schema, JavaScript, CSS, and favicon from the application origin. Both Docker images include the assets and license notices from `swagger-ui-dist@5.36.0` under `app/static/swagger-ui/`. External schema validation and ReDoc are disabled. To update the assets, run `npm pack swagger-ui-dist@<version>` during development, replace the vendored files and notices, and repeat the browser and offline checks. [Swagger UI 5.36.0 release](https://github.com/swagger-api/swagger-ui/releases/tag/v5.36.0)

## Configuration

Defaults let the API start immediately. Set variables in the process environment before startup. [`.env.example`](.env.example) is a reference and the app reads the process environment directly. For Compose, pass overrides through the service's environment.

| Environment variable | Default | Meaning |
| --- | --- | --- |
| `DATABASE_PATH` | `./data/docsearch.db` | Local SQLite file. The Docker image uses `/app/data/docsearch.db`. |
| `CHUNK_SIZE` | `800` | Maximum characters per chunk |
| `CHUNK_OVERLAP` | `120` | Target overlap, from zero to one less than chunk size |
| `MAX_FILE_SIZE_BYTES` | `5242880` | Maximum bytes per file |
| `MAX_FILES_PER_REQUEST` | `10` | Maximum file parts per request |
| `MAX_TOTAL_UPLOAD_BYTES` | `20971520` | Aggregate file bytes per request |
| `MAX_QUERY_LENGTH` | `500` | Maximum Unicode characters before trimming |
| `MAX_QUERY_TERMS` | `32` | Maximum distinct tokens |
| `DEFAULT_TOP_K` | `5` | Default result limit |
| `MAX_TOP_K` | `50` | Maximum result limit, capped at 50 |

Changes to chunk settings or boundary rules apply to new uploads. Existing chunks retain their offsets and indexed terms. To apply updated boundaries to existing documents, ingest their source files into a fresh database.

## Limitations and next steps

- Lexical matching needs shared terms. Translation, synonyms, and inflection variants need explicit support or exact query terms.
- Only UTF-8 plain-text uploads are supported. Binary detection uses invalid UTF-8 and control characters as signals.
- Long whitespace-delimited runs can still produce searchable fragments when split. Shorter overlaps can reduce context, and overlapping chunks from one document can rank together.
- Contentful FTS5 duplicates chunk text for simpler synchronization and counting. One SQLite writer and per-request query tokenization suit a small collection. Benchmark write contention, index size, and search latency before increasing the workload.
- Priorities for further work are a labeled bilingual retrieval evaluation and tests for any tokenizer or chunking changes it motivates.
