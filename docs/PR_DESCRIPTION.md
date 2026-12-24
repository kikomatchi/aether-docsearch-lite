# DocSearch Lite

## Summary

My submission is DocSearch Lite, an offline FastAPI service for ingesting and searching English and Bahasa Indonesia text files. I focused on a small, maintainable API that supports batch uploads, BM25-ranked chunks with source offsets, full document retrieval, and index health checks. I used AI-assisted development as documented in `docs/AI_USAGE.md`.

## Implementation and design

- I used SQLite with FTS5 for a simple local index and native BM25 ranking. Transactions keep documents, chunks, and the index synchronized, while exact byte duplicates reuse the stored document ID.
- I chose a target chunk size of 800 characters and 120 characters of overlap. Word-aligned boundaries preserve complete terms where possible, and the original character offsets remain available. The same Unicode tokenization is used for text and query terms.
- The service validates UTF-8 files, filenames, upload limits, and query inputs. Its Docker container runs as a non-root user, and a named volume preserves the database across restarts.
- I added offline Swagger UI at `/docs` to make the API easier to demonstrate. Its OpenAPI schema, pinned Swagger UI 5.36.0 assets, and license notices are served locally. External schema validation is disabled.

## Run and test

```sh
docker compose up --build
docker compose build test
docker compose run --rm test
```

The API is available at `http://localhost:8000`, and the browser demo is available at `http://localhost:8000/docs`. The repository's `README.md` contains Python setup, configuration, and curl examples.

## Verification

I verified the project through automated tests, an AI-assisted Docker and browser verification run, and my own manual API demonstration. All 82 tests passed locally and in Docker. The six-document test corpus produced seven chunks, with all six query rankings and 14 snippet offsets matching the expected results. The named volume retained search and document responses after restart.

The automated browser check exercised all four Swagger operations, including a two-file upload, with no external page requests. The isolated Docker runtime also served the docs and assets with networking disabled. I personally repeated the API demonstration from my terminal and in Swagger UI, covering search, ingestion, document retrieval, invalid input, and persistence. Detailed results are in `docs/EVIDENCE.md`.

## Stretch work and limits

I completed persistent SQLite storage and added a GitHub Actions test workflow. Revision `3dcbab8` passed GitHub Actions on both the [push](https://github.com/kikomatchi/aether-docsearch-lite/actions/runs/51551949999) and [pull request](https://github.com/kikomatchi/aether-docsearch-lite/actions/runs/51552370397) triggers. Search is lexical, supported input is UTF-8 plain text, and SQLite serializes writes. With more time, I would add a labeled bilingual retrieval evaluation.

## Status

- I completed and verified the core API, persistence, 82 tests, and offline Swagger UI.
- I completed my manual terminal and browser demonstrations; the evidence is in `docs/EVIDENCE.md`.
- I confirmed with the recruiter that AI-generated sample documents are acceptable for demonstrating the system. Their provenance is disclosed in `docs/AI_USAGE.md`.
- Hosted CI passed for revision `3dcbab8` on both push and pull request. The repository is accessible for review.
