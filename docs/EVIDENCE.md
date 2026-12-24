# Verification evidence

I collected this evidence from AI-assisted automated verification and my own hands-on demonstrations. I used Codex to execute the automated Docker, HTTP, and browser checks. My manual terminal and Swagger checks are recorded separately below. Commands and results retain their original measured values.

The Docker verification on 24 December 2026 used revision `229d618`, before the Swagger UI change, and all six fictional demonstration documents under `sample_documents/`. Docker Engine 29.1.3 and Compose v5.0.0 ran the Linux images. The running application reported Python 3.12.13, SQLite 3.46.1, and UID 10001.

## Docker build and tests

```sh
docker compose -p docsearch-lite-final build app test
docker compose -p docsearch-lite-final run --rm --no-TTY --pull never test
docker compose -p docsearch-lite-final up --detach --no-build --pull never --wait --wait-timeout 35 app
```

Both images built, the complete pytest suite passed with the test service's `network_mode: none`, and Compose reported the application healthy at `127.0.0.1:8000`.

```text
docsearch-lite-final-app:latest sha256:777f69966c753fcd71057b019a54e9a72756be54c7cf5aad8922ceb348641668
docsearch-lite-final-test:latest sha256:cfce86626128a796c5702cb523e8a7ac686eadf8f09d1665b025cf659b32626b

........................................................................ [ 93%]
.....                                                                    [100%]
77 passed in 0.90s
```

## HTTP checks on Docker Compose

The verification script made HTTP requests to the running server with Python's standard-library HTTP client. Equivalent curl commands appear below with the captured responses. The Compose project started with a fresh named volume.

### Health before upload

```sh
curl -i http://localhost:8000/health
```

```text
HTTP 200
{"status":"healthy","documents_indexed":0,"chunks_indexed":0}
```

### Upload the six samples

```sh
curl -i -X POST http://localhost:8000/ingest \
  -F "files=@sample_documents/annual_leave_policy.txt" \
  -F "files=@sample_documents/kebijakan_cuti_tahunan.txt" \
  -F "files=@sample_documents/panduan_keamanan_informasi.txt" \
  -F "files=@sample_documents/prosedur_pengajuan_lembur.txt" \
  -F "files=@sample_documents/remote_work_guidelines.txt" \
  -F "files=@sample_documents/travel_reimbursement_policy.txt"
```

```text
HTTP 201
{"documents_indexed":6,"chunks_indexed":7,"duplicates_skipped":0,"documents":[{"document_id":"b1bd7c97a60c4a2b82bbcc40ee340b92","file_name":"annual_leave_policy.txt","chunk_count":1},{"document_id":"9cbffa0d276f4707b08273108f826e7e","file_name":"kebijakan_cuti_tahunan.txt","chunk_count":1},{"document_id":"5f821303a61f49b88ac56b2583e26cf6","file_name":"panduan_keamanan_informasi.txt","chunk_count":1},{"document_id":"de78c730abc240d4a76d8011f6fcb6da","file_name":"prosedur_pengajuan_lembur.txt","chunk_count":1},{"document_id":"2b2e5e9c249a4c4b9902384124a904b1","file_name":"remote_work_guidelines.txt","chunk_count":1},{"document_id":"b68c618408494be2b730967f39df727c","file_name":"travel_reimbursement_policy.txt","chunk_count":2}],"duplicates":[]}
```

The upload indexed six documents and seven chunks. Resending the same batch returned HTTP 200 and 6 duplicates, with zero new documents or chunks and the same document IDs.

### Search and ranking

```sh
curl -i "http://localhost:8000/search?q=pengajuan%20lembur&k=5"
```

```text
HTTP 200
{"query":"pengajuan lembur","k":5,"count":2,"results":[{"chunk_id":4,"document_id":"de78c730abc240d4a76d8011f6fcb6da","file_name":"prosedur_pengajuan_lembur.txt","snippet":"Prosedur Pengajuan Lembur\n\nPekerjaan lembur dapat diajukan apabila terdapat tugas mendesak yang tidak dapat diselesaikan dalam jam kerja reguler. Karyawan harus mengisi formulir pengajuan lembur pada portal internal sebelum memulai pekerjaan tambahan dan memperoleh persetujuan dari atasan langsung.\n\nFormulir harus memuat alasan lembur, perkiraan durasi, dan pekerjaan yang akan diselesaikan. Setelah pekerjaan selesai, karyawan mencatat durasi aktual agar tim sumber daya manusia dapat memeriksa kesesuaian laporan.\n\nPengajuan lembur berbeda dengan pengajuan cuti tahunan. Apabila karyawan membutuhkan penggantian biaya transportasi terkait pekerjaan lembur, biaya tersebut harus diajukan secara terpisah melalui prosedur reimbursement.","score":4.051538098190819,"start_offset":0,"end_offset":738},{"chunk_id":2,"document_id":"9cbffa0d276f4707b08273108f826e7e","file_name":"kebijakan_cuti_tahunan.txt","snippet":"Kebijakan Cuti Tahunan\n\nKaryawan dapat mengajukan cuti tahunan melalui portal internal paling lambat lima hari kerja sebelum tanggal cuti. Pengajuan cuti harus mencantumkan periode ketidakhadiran dan rencana serah terima tugas. Atasan langsung bertanggung jawab memeriksa jadwal tim sebelum memberikan persetujuan.\n\nKaryawan perlu memastikan pekerjaan yang mendesak telah dialihkan kepada rekan yang ditunjuk. Apabila terjadi keadaan darurat, pemberitahuan dapat dilakukan sesegera mungkin kepada atasan. Tim sumber daya manusia membantu karyawan memeriksa sisa cuti dan status pengajuan melalui portal.","score":1.1476244876451747,"start_offset":0,"end_offset":603}]}
```

| Query | First result | Results with `k=5` | First score |
| --- | --- | ---: | ---: |
| `annual leave request` | `annual_leave_policy.txt` | 3 | 4.106322347199496 |
| `receipt reimbursement` | `travel_reimbursement_policy.txt` | 4 | 1.466390523025963 |
| `remote work arrangements` | `remote_work_guidelines.txt` | 2 | 4.588998960446674 |
| `pengajuan cuti tahunan` | `kebijakan_cuti_tahunan.txt` | 2 | 3.7352459508059326 |
| `keamanan informasi` | `panduan_keamanan_informasi.txt` | 1 | 3.735097510971383 |
| `pengajuan lembur` | `prosedur_pengajuan_lembur.txt` | 2 | 4.051538098190819 |

Each query returned the expected first result. With `k=1`, each endpoint response contained the same first hit as with `k=5`. For each query, a read-only SQLite check independently selected matching rows with native `bm25()` and ordered them by ascending native score and chunk ID. All 6 API result lists matched the native row order and negated scores.

### Retrieve original text and check offsets

```sh
curl -i http://localhost:8000/documents/de78c730abc240d4a76d8011f6fcb6da
```

```text
HTTP 200
{"document_id":"de78c730abc240d4a76d8011f6fcb6da","file_name":"prosedur_pengajuan_lembur.txt","chunk_count":1,"character_count":739,"created_at":"2026-12-24T07:36:58.365020Z","text":"Prosedur Pengajuan Lembur\n\nPekerjaan lembur dapat diajukan apabila terdapat tugas mendesak yang tidak dapat diselesaikan dalam jam kerja reguler. Karyawan harus mengisi formulir pengajuan lembur pada portal internal sebelum memulai pekerjaan tambahan dan memperoleh persetujuan dari atasan langsung.\n\nFormulir harus memuat alasan lembur, perkiraan durasi, dan pekerjaan yang akan diselesaikan. Setelah pekerjaan selesai, karyawan mencatat durasi aktual agar tim sumber daya manusia dapat memeriksa kesesuaian laporan.\n\nPengajuan lembur berbeda dengan pengajuan cuti tahunan. Apabila karyawan membutuhkan penggantian biaya transportasi terkait pekerjaan lembur, biaya tersebut harus diajukan secara terpisah melalui prosedur reimbursement.\n"}
```

All 6 retrieved texts matched the UTF-8 source files exactly. All 14 search snippets matched their source character slices. The read-only SQLite check verified all 7 stored chunk slices, the 800-character maximum, and coverage of every non-whitespace character. For the travel policy, the following selected fields from the two search hits show the nonzero second start offset.

```sh
curl -i "http://localhost:8000/search?q=receipt%20reimbursement&k=5"
```

```json
[
  {
    "chunk_id": 6,
    "document_id": "b68c618408494be2b730967f39df727c",
    "file_name": "travel_reimbursement_policy.txt",
    "score": 1.466390523025963,
    "start_offset": 0,
    "end_offset": 688
  },
  {
    "chunk_id": 7,
    "document_id": "b68c618408494be2b730967f39df727c",
    "file_name": "travel_reimbursement_policy.txt",
    "score": 0.7405960520296104,
    "start_offset": 572,
    "end_offset": 1283
  }
]
```

### Health after upload and invalid inputs

```sh
curl -i http://localhost:8000/health
curl -i "http://localhost:8000/search?q=%2A%21"
curl -i http://localhost:8000/documents/unknown-document
```

```text
HTTP 200
{"status":"healthy","documents_indexed":6,"chunks_indexed":7}

HTTP 400
{"error":{"code":"NO_SEARCH_TERMS","message":"Search query must contain a searchable term."}}

HTTP 404
{"error":{"code":"DOCUMENT_NOT_FOUND","message":"The requested document was not found."}}
```

A query for `zzznomatchqqq` returned HTTP 200 with an empty results array.

## Persistence after container restart

```sh
docker compose -p docsearch-lite-final restart app
```

```text
Container started before restart  2026-12-24T07:35:47.339486531Z
Container started after restart   2026-12-24T07:36:59.703770933Z
Named volume                      docsearch-lite-final_docsearch-data
Health after restart              {"status":"healthy","documents_indexed":6,"chunks_indexed":7}
Identical search responses        6
Identical document responses      6
```

Docker reported the same container and named volume with a new start time. The script waited for the health check and compared the complete decoded responses, including IDs, scores, snippets, offsets, and original text.

## Offline runtime

```sh
docker run --detach --rm --name docsearch-lite-final-offline --network none --pull never docsearch-lite-final-app
docker exec -i docsearch-lite-final-offline python -u -
```

The script passed the six source texts through standard input, uploaded them to Uvicorn over `127.0.0.1:8000`, and verified the image ID matched the Compose application. Docker reported `network=none` and a healthy container. The script observed only the loopback interface (`lo`). The lines below show the HTTP statuses and selected response fields from the offline run.

```text
200 GET /health {"status":"healthy","documents_indexed":0,"chunks_indexed":0}
201 POST /ingest {"documents_indexed":6,"chunks_indexed":7,"duplicates_skipped":0}
200 GET /search?q=pengajuan%20lembur&k=5 {"count":2,"file_name":"prosedur_pengajuan_lembur.txt","score":4.051538098190819,"start_offset":0,"end_offset":738}
200 GET /documents/b5d6e78d82a14b67a5ba532106380e76 {"file_name":"prosedur_pengajuan_lembur.txt","character_count":739,"chunk_count":1}
200 GET /health {"status":"healthy","documents_indexed":6,"chunks_indexed":7}
200 POST /ingest {"duplicates_skipped":6}
400 GET /search?q=%2A%21 NO_SEARCH_TERMS
404 GET /documents/unknown-document DOCUMENT_NOT_FOUND
```

All 6 original documents and 14 returned snippet offsets matched the source files. All 6 query results matched native BM25, and the read-only check verified all 7 stored chunk slices. The ranked top results, scores, and offsets matched the Compose run.

## Previous checks and verification

Before the chunk-boundary fix, synthetic-fixture checks recorded 72 passing tests locally and in Docker, container-replacement persistence, and offline HTTP responses. After the fix, the earlier local run recorded 77 passing tests in 1.17 seconds and checked the six demonstration documents through FastAPI TestClient. The Docker runs above cover the updated revision through the actual HTTP server.

Hosted GitHub Actions was checked separately. I have documented my AI usage and the recruiter's acceptance of AI-generated sample documents in [AI_USAGE.md](AI_USAGE.md).

## My manual terminal demonstration

On 24 December 2026, I ran the following checks from my Windows terminal against the running Docker Compose API, with ChatGPT guidance. The sample corpus was already indexed before my demonstration. I recorded the following results from my terminal.

| Operation | Observed result |
| --- | --- |
| `GET /health` | Healthy, 6 documents, 7 chunks |
| `GET /search?q=pengajuan%20cuti%20tahunan&k=3` | 2 results; `kebijakan_cuti_tahunan.txt` ranked first (score 3.7352459508059326) |
| `GET /documents/9cbffa0d276f4707b08273108f826e7e` | Full original leave-policy text, 604 characters, 1 chunk |
| `GET /search?q=receipt%20reimbursement&k=2` | 2 chunks from the travel policy, offsets [0, 688) and [572, 1283), 116-character overlap |
| `POST /ingest` with the existing travel policy | HTTP 200, 0 new documents, 0 new chunks, 1 duplicate |
| `GET /search?q=` | HTTP 400, `EMPTY_QUERY` |
| `GET /documents/unknown` | HTTP 404, `DOCUMENT_NOT_FOUND` |
| `GET /search?q=zzznomatchqqq` | HTTP 200, `count: 0`, `results: []` |
| `docker compose restart app` followed by health and the first search | Healthy, 6 documents, 7 chunks; the repeated search retained both result IDs, scores, snippets and offsets |

## Offline Swagger UI verification

I used Codex to add and verify Swagger UI 5.36.0 on 24 December 2026. The original 77 tests passed before the change. The five new tests exercise the docs HTML, local JavaScript, CSS, favicon, and the four-operation OpenAPI schema with a multipart file array.

```sh
python -m pytest -q
docker compose -p docsearch-lite-final build app test
docker compose -p docsearch-lite-final run --rm --no-TTY --pull never test
```

Local Python output

```text
..................................................................................                                          [100%]
82 passed in 1.48s
```

Docker test output

```text
........................................................................ [ 87%]
..........                                                               [100%]
82 passed in 1.04s
```

### Browser requests and multipart upload

Playwright 1.66.1 drove Chrome 159.0.8154.113 against local Uvicorn and a separate Docker runtime. Both runs loaded `/docs`, `/openapi.json`, the JavaScript, CSS, and favicon from the application origin with HTTP 200. The browser test monitored page requests, blocked any requests to other hosts, and checked the live response shown for each operation.

| Target | Operations rendered | Upload through Try it out | External page requests | Page errors |
| --- | ---: | --- | ---: | ---: |
| local Python | 4 | HTTP 201, 2 files, 2 chunks | 0 | 0 |
| Docker runtime | 4 | HTTP 201, 2 files, 2 chunks | 0 | 0 |

In both runs, **Add string item** created a second file picker. **Execute** uploaded one English and one Indonesian file in a single POST. Searching for `pengajuan cuti` with `k=1` returned `swagger-indonesian.txt` with score `0.000001938983050847458` and offsets `[0, 57)`. Document retrieval returned the original text, and that slice exactly matched the snippet. Health returned HTTP 200 before and after upload, with the index growing from zero documents and chunks to two of each.

### Isolated Docker runtime

```sh
docker run --detach --rm --name docsearch-swagger-offline --network none --pull never docsearch-lite-final-app
```

An HTTP probe through `docker exec` requested each page and asset over loopback and verified its contents. The output below includes the container's confirmed network mode.

```text
200 /docs 881 bytes
200 /openapi.json 5852 bytes
200 /docs-assets/swagger-ui-bundle.js 1806268 bytes
200 /docs-assets/swagger-ui.css 205828 bytes
200 /docs-assets/favicon-32x32.png 628 bytes
200 /docs-assets/LICENSE 11358 bytes
200 /docs-assets/NOTICE 55 bytes
200 /docs-assets/swagger-ui-bundle.js.LICENSE.txt 4606 bytes
interfaces=lo
network=none
```

### Compose deployment

Compose replaced the application container using the new image and existing named volume. The deployed docs responded over HTTP, and six search responses and six document responses matched exactly before and after the update.

```json
{"docs_url": "http://localhost:8000/docs", "health": {"status": "healthy", "documents_indexed": 6, "chunks_indexed": 7}, "identical_search_responses": 6, "identical_document_responses": 6}
```

## My manual Swagger UI demonstration

I opened `http://localhost:8000/docs` and repeated the browser demo after the Swagger UI change. I confirmed that health, document upload, search, and document retrieval were available through **Try it out**. The following results include the responses I shared during the demonstration and the behavior I confirmed manually.

| Operation | Observed result |
| --- | --- |
| Health check and ingestion | Both operations completed successfully through Swagger UI |
| Search for `pengajuan cuti tahunan` with `k=3` | 2 results; `kebijakan_cuti_tahunan.txt` ranked first at 3.7352459508059326 and `prosedur_pengajuan_lembur.txt` ranked second at 2.956412148416072 |
| Retrieve `9cbffa0d276f4707b08273108f826e7e` | Original leave-policy text, 604 characters, 1 chunk |
| Search for `!!!` | HTTP 400; the punctuation-only query was rejected |

I also learned that the Swagger input field accepts the query value itself. Entering `q=!!!` instead of `!!!` introduces the valid token `q`, so that request returns HTTP 200 with no matches. Using only `!!!` produced the expected error response.

## Hosted CI and final local review

The GitHub Actions Tests workflow for the pre-Swagger revision `4a1eb7d` completed successfully (run `51540690756`). In the subsequent ChatGPT-assisted final local review, the complete updated suite returned `82 passed in 1.28s`. A separate temporary-database check indexed six documents and seven chunks, verified all six top-ranked results and their source offsets, and retained the data after restart. Hosted CI passed for revision `3dcbab8` on both the [push](https://github.com/kikomatchi/aether-docsearch-lite/actions/runs/51551949999) and [pull request](https://github.com/kikomatchi/aether-docsearch-lite/actions/runs/51552370397) triggers.
