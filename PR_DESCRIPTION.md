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

Both Docker images built and all 77 tests passed in the isolated test container. The Compose application ingested all six demonstration documents into seven chunks and served all four HTTP endpoints. For six English and Bahasa Indonesia queries, API ordering and scores matched native SQLite BM25. All six retrieved texts and all 14 returned snippet slices matched the source files. A container restart preserved all six search responses and all six document responses on the named volume. The same sample workflow and ranking checks passed in a separate container started with `--network none --pull never`. The candidate subsequently ran the four API operations, error cases, duplicate detection, and a restart from the local terminal. See [EVIDENCE.md](EVIDENCE.md).

## Stretch work and limits

SQLite persistence is implemented and verified. A GitHub Actions workflow is included. Hosted CI status remains unverified in this review. Search relies on shared query and document terms, input is limited to UTF-8 text files, and SQLite serializes writes.

## Status

- The Docker build, 77 tests, six-sample API workflow, restart persistence, and offline runtime are verified.
- The candidate's review-driven chunking correction is documented. Sample authorship and final disclosure review remain open. See [AI_USAGE.md](AI_USAGE.md).
- Hosted CI status remains unverified.
- Reviewer access and publication require candidate approval.
