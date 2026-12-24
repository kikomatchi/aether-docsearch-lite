# Candidate-authored sample documents

**Pending candidate authorship.** Add at least five original, short UTF-8 `.txt` documents you wrote yourself. Include at least two English documents and two Bahasa Indonesia documents. Use fictional policies and workflows without real personal data or private organization details.

Possible topics include leave policy, kebijakan cuti, reimbursement, remote work, information security, and panduan pengajuan lembur. Reuse a few searchable terms across distinct topics to exercise ranking. Make one document longer than 800 characters to demonstrate chunking and offsets with the default settings.

After adding the files, upload them in batches through `POST /ingest`. Try a few queries in each language and compare snippets to the text returned by `GET /documents/{document_id}`.

The material under `tests/fixtures/` is AI-generated synthetic verification data and is separate from the candidate's submission samples.
