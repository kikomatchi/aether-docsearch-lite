# DocSearch Lite

DocSearch Lite is an offline HTTP API for searching UTF-8 text documents in English and Bahasa Indonesia. It supports batch uploads, BM25-ranked chunks with source offsets, full document retrieval, and index health checks.

## Run with Docker

Use Docker Engine and Docker Compose v2 or later. Build and start the service from the repository root.

```sh
docker compose up --build
```

The API listens at `http://localhost:8000`. After the build, start the cached image offline with `docker compose up --no-build --pull never`. The named volume `docsearch-data` retains the SQLite database across container replacement and a normal `docker compose down`. Keep that volume to retain the data.

Build the isolated test image once, then run tests.

```sh
docker compose build test
docker compose run --rm test
```

The test container has no network interface beyond loopback and uses temporary SQLite databases. The normal Compose startup runs only the API service.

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

Run the full suite with `python -m pytest -q`. Tests use pytest and FastAPI's TestClient with its supported HTTPX-compatible `httpx2` transport. Check the local SQLite build with the following command.

```sh
python -c "import sqlite3; c=sqlite3.connect(':memory:'); c.execute('CREATE VIRTUAL TABLE probe USING fts5(content)'); print(sqlite3.sqlite_version)"
```

## API

| Method and path | Result |
| --- | --- |
| `GET /health` | Index availability and actual document and indexed chunk counts |
| `POST /ingest` | Upload one or more parts named `files` and return counts and document IDs |
| `GET /search?q=pengajuan%20cuti&k=5` | Up to `k` matching chunks with filenames, full chunk snippets, scores, and offsets |
| `GET /documents/{document_id}` | Full original text, filename, character and chunk counts, and UTC creation timestamp |
| `GET /docs` | Offline interactive Swagger UI |
| `GET /openapi.json` | Local OpenAPI schema |

Open [the interactive API docs](http://localhost:8000/docs) after starting the application. Expand an endpoint, select **Try it out**, fill in the inputs, and select **Execute**. For `POST /ingest`, choose a `.txt` file and use **Add string item** to add each additional file. Run `GET /search` with a query such as `pengajuan cuti`, then copy a returned document ID into `GET /documents/{document_id}`. Use `GET /health` to see the index totals.

FastAPI renders the page from the local OpenAPI schema. The official Swagger UI 5.36.0 bundle, stylesheet, favicon, and upstream license notices are checked into `app/static/swagger-ui/` from the exact `swagger-ui-dist@5.36.0` npm package. The Python app and both Docker images use those files directly. Setup requires no Node.js for the documentation UI, and the browser loads its assets and schema from the application origin with the external validator disabled. For an upgrade, run `npm pack swagger-ui-dist@<version>` during development, replace the vendored files and license notices from that distribution, and repeat the browser and offline checks. [Swagger UI 5.36.0 release](https://github.com/swagger-api/swagger-ui/releases/tag/v5.36.0)

These requests use synthetic test fixtures. On Windows PowerShell, invoke `curl.exe`. Replace `<id>` with the returned document ID.

```sh
curl http://localhost:8000/health
curl -X POST http://localhost:8000/ingest \
  -F "files=@tests/fixtures/english.txt" \
  -F "files=@tests/fixtures/indonesian.txt"
curl "http://localhost:8000/search?q=pengajuan%20cuti&k=5"
curl "http://localhost:8000/documents/<id>"
```

Health reports two documents and two chunks after a fresh import of both fixtures.

```json
{"status":"healthy","documents_indexed":2,"chunks_indexed":2}
```

New documents produce HTTP 201. When all files already exist, the service returns HTTP 200 with zero new counts and lists the existing IDs under `duplicates`. A mixed batch reports fresh files in `documents` and skipped files in `duplicates`. The first stored filename remains the display name for identical bytes, and changed bytes create a new document even when a filename is reused. Search misses return HTTP 200 with an empty `results` array.

Errors use `{"error":{"code":"NO_SEARCH_TERMS","message":"Search query must contain a searchable term."}}`. Content errors use 400, unknown documents 404, size or file count violations 413, unsupported types 415, missing required parameters or invalid `k` 422, and unavailable storage 503. See [EVIDENCE.md](EVIDENCE.md) for recorded responses from all four endpoints.

## Architecture and decisions

- **HTTP and ingestion.** FastAPI handles HTTP validation, typed responses, and OpenAPI with little setup. Uploads accept UTF-8 `.txt` files and reject empty text, invalid UTF-8, and binary control characters. Multipart files spool to memory or disk. The request stream has a hard ceiling of the aggregate file limit plus 64 KiB for multipart overhead, and file reads enforce per-file and aggregate byte limits. Filenames are sanitized display labels. Each validated batch commits atomically. A unique SHA-256 digest detects exact byte duplicates, while a stored UUID serves as the document identifier.
- **Chunking.** An 800-character window typically holds several sentences, with a target overlap of 120 characters for nearby context. The splitter prefers paragraph, sentence, then whitespace breaks in the latter half of the window. It can use an earlier whitespace boundary to keep a word whole. A whitespace-delimited run longer than the window can still be split at the size limit. If the target overlap begins mid-word, the next chunk advances to a whitespace boundary within the covered text when one exists. This can shorten or eliminate overlap. Snippets trim surrounding whitespace and retain zero-based, end-exclusive offsets into the original Unicode string. Thus `text[start_offset:end_offset] == snippet`, including for multibyte characters and CRLF source documents.
- **Storage.** SQLite provides persistence and transactions in a local file. The `documents` table stores original text and metadata, and `chunks` holds the slices with foreign keys and ordinal positions. Triggers insert, update, or delete matching rows in the contentful `chunks_fts` index in the same transaction. Each operation opens and closes its own connection. Write-ahead logging lets readers work while one writer holds the write lock. Concurrent writers serialize, subject to SQLite's connection timeout.
- **Retrieval.** FTS5 provides an inverted index and native BM25 ranking using SQLite. Both index and query use `unicode61` for Unicode case handling, token boundaries, and Latin diacritic folding. The service tokenizes bounded queries in temporary FTS5 tables, deduplicates terms, quotes them as literals, and joins them with OR. Parameter binding separates the resulting expression from SQL. English and Indonesian share this pipeline. Keeping stopwords and omitting stemming keeps behavior predictable for both languages and avoids language-specific dependencies.
- **BM25.** Each matching term contributes to a chunk's relevance. Repeating a term increases its contribution with diminishing returns, rarer terms usually contribute more through inverse document frequency, and length normalization reduces the advantage of long chunks. SQLite returns lower native BM25 values for better matches. The API negates those values, so larger returned scores rank higher, with ascending chunk ID for ties. Scores express relative relevance within the current corpus.
- **Offline runtime.** Installation and image builds can use the network. The running service needs only Python, installed libraries, the local SQLite file, and the checked-in Swagger UI assets. ReDoc is disabled. The Docker API binds to the host loopback interface. The API is intended for a trusted local environment.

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

Six fictional sample documents are included for demonstration and retrieval testing. See [sample documents](sample_documents/README.md) for example search queries.
