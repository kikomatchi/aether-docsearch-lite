# DocSearch Lite

## Summary

This change implements an offline FastAPI service for ingesting and searching English and Bahasa Indonesia text files. A client can upload a batch, retrieve BM25-ranked chunks and character offsets, fetch the original document, and check index health.

## Implementation and design

- Uploads validate UTF-8, filenames, and batch limits before writing. SQLite transactions keep document rows, chunks, and the FTS5 index synchronized. Exact byte duplicates reuse the stored document ID.
- Chunking targets 800 characters with 120 characters of overlap and retains source offsets. SQLite handles Unicode tokenization for both documents and queries. Quoted query terms use OR matching with native BM25 and a stable chunk-ID tie break.
- The container runs as a non-root user. A named volume keeps the index across container replacement. The test service uses isolated temporary databases and runs with networking disabled.
- FastAPI serves an offline Swagger UI at `/docs`. It uses the local OpenAPI schema and pinned Swagger UI 5.36.0 JavaScript, CSS, and favicon. Upstream notices are included in both Docker images and external schema validation is disabled.

## Run and test

```sh
docker compose up --build
docker compose build test
docker compose run --rm test
```

The API is available on `http://localhost:8000` with interactive documentation at `http://localhost:8000/docs`. For Python setup, configuration, and curl commands, see [README.md](README.md).

## Verification

Both Docker images built and all 82 tests passed locally and in the isolated test container. Chrome rendered the docs and completed all four **Try it out** operations against local Python and Docker, including a two-file upload, with zero external page requests. A Docker container started with `--network none --pull never` served the HTML, OpenAPI schema, assets, and license notices. See [EVIDENCE.md](EVIDENCE.md).

The six-sample API run verified seven indexed chunks, native BM25 ordering and scores, all six original texts, and 14 snippet offsets. The named volume retained search and document responses after restart. The candidate independently verified the four API operations, error cases, duplicate detection, and restart behavior from the local terminal.

## Stretch work and limits

SQLite persistence is implemented and verified. A GitHub Actions workflow is included. Hosted CI status remains unverified in this review. Search relies on shared query and document terms, input is limited to UTF-8 text files, and SQLite serializes writes.

## Status

- The Docker build, 82 tests, offline browser demo, six-sample API workflow, and restart persistence are verified.
- The candidate's review-driven chunking correction is documented. Sample authorship and final disclosure review remain open. See [AI_USAGE.md](AI_USAGE.md).
- Hosted CI status remains unverified.
- Reviewer access and publication require candidate approval.
