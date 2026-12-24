# DocSearch Lite

## Summary

This change implements an offline FastAPI service for ingesting and searching English and Bahasa Indonesia text files. A client can upload a batch, retrieve BM25-ranked chunks and character offsets, fetch the original document, and check index health.

## Implementation and design

- Uploads validate UTF-8, filenames, and batch limits before writing. SQLite transactions keep document rows, chunks, and the FTS5 index synchronized. Exact byte duplicates reuse the stored document ID.
- Chunking targets 800 characters with 120 characters of overlap and retains source offsets. SQLite handles Unicode tokenization for both documents and queries. Quoted query terms use OR matching with native BM25 and a stable chunk-ID tie break.
- The container runs as a non-root user. A named volume keeps the index across container replacement. The test service uses isolated temporary databases and runs with networking disabled.

## Run and test

```sh
docker compose up --build
docker compose build test
docker compose run --rm test
```

The API is available on `http://localhost:8000`. For Python setup, configuration, and curl commands, see [README.md](README.md).

## Verification

All 77 tests passed locally after the chunk-boundary fix. The prior revision passed 72 tests in Docker, exercised all four HTTP endpoints, retained stored responses after container replacement, and served requests with Docker networking disabled. A follow-up in-process API check verified all six demonstration documents, seven indexed chunks, correct top-ranked results, snippet offsets, duplicates, and persistence. See [EVIDENCE.md](EVIDENCE.md). The updated revision still needs Docker and hosted CI verification.

## Stretch work and limits

SQLite persistence is implemented and verified. A GitHub Actions workflow is included and awaiting its first hosted run. Search relies on shared query and document terms, input is limited to UTF-8 text files, and SQLite serializes writes.

## Status

- The API, SQLite persistence, local tests, and demonstration sample checks are complete.
- Six demonstration samples are included. Sample authorship, a candidate correction, and final disclosure review remain open (see `AI_USAGE.md`).
- Docker offline checks on the updated revision and hosted CI remain unverified.
- Reviewer access and publication require candidate approval.
