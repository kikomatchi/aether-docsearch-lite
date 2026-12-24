# Sample documents

This directory contains six fictional UTF-8 text documents for demonstration and retrieval testing. They contain no real personal data. Three are in English and three are in Bahasa Indonesia. The travel reimbursement policy exceeds the default 800-character chunk size, and selected topics share vocabulary to exercise BM25 ranking.

| File | Example query |
| --- | --- |
| `annual_leave_policy.txt` | annual leave request |
| `travel_reimbursement_policy.txt` | receipt reimbursement |
| `remote_work_guidelines.txt` | remote work arrangements |
| `kebijakan_cuti_tahunan.txt` | pengajuan cuti tahunan |
| `panduan_keamanan_informasi.txt` | keamanan informasi |
| `prosedur_pengajuan_lembur.txt` | pengajuan lembur |

Upload the files through `POST /ingest`. Search for the example queries and compare each snippet with the corresponding character slice of the document returned by `GET /documents/{document_id}`.

Separate automated-test fixtures are available under `tests/fixtures/`. See [AI_USAGE.md](../docs/AI_USAGE.md) for the development and sample provenance disclosure.
