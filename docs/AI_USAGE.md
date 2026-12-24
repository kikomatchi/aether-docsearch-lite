# AI usage

## Tools I used

- **OpenAI Codex:** I used Codex to propose and implement the architecture, write the Python application and automated tests, configure Docker and CI, run verification, and draft the project documentation and pull request description.
- **ChatGPT:** I used ChatGPT to clarify the assignment, prepare implementation instructions for Codex, conduct separate code reviews, and guide my manual API demonstrations.

## My contribution and design decisions

I directed the project scope and development workflow. I chose to focus on an offline lexical search service using BM25, without the optional LLM integration. I also prioritized SQLite persistence, error handling, and testing before adding Swagger UI for an easier browser-based demonstration.

My main contributions were setting the development direction, deciding which features and fixes to prioritize, requesting follow-up reviews, and testing the API manually. Codex implemented the application and automated tests with AI assistance; I do not claim independent authorship of that code.

## How I improved the AI-generated implementation

After the initial implementation, I requested a separate code review through ChatGPT. The review found that calculating the next chunk start as `end - overlap` could split an ordinary word and introduce an artificial searchable term into the FTS5 index. For example, `manager` could produce the fragment `anager`, which incorrectly returned a search result.

I decided to address this issue before submission and directed Codex to align overlap boundaries with whole words when possible, while preserving the source offsets, the maximum chunk size, and coverage of the original text. Codex implemented the fix and added five regression tests. I requested another ChatGPT review to verify the corrected behavior. The artificial fragments no longer returned results, and all 77 tests passed. The correction is recorded in commit `97040ef`.

This was an AI-assisted finding and implementation. My contribution was to prioritize the correction and direct the review, fix, and follow-up verification. Separately, Codex corrected the Docker ignore rules after discovering Python bytecode in the built images, then rebuilt and inspected them.

## How I verified the project

I used Codex to run pytest locally and in Docker, exercise the four HTTP endpoints against a running server, compare snippets with the original text, check BM25 ranking, restart the container, and test the service with Docker networking disabled. After the Swagger UI change, all 82 automated tests passed. Codex also verified the browser workflow with Playwright and confirmed that the Swagger UI uses local assets and makes no external page requests.

I then ran my own hands-on demonstration using `curl.exe` and Docker Compose, with ChatGPT guidance. I checked service health, searched in both languages, retrieved an original document, examined chunk offsets and overlap, uploaded a duplicate, tested invalid input and empty results, and restarted the container. The same six documents and seven chunks remained available after restart, and the repeated search returned the same IDs, scores, snippets, and offsets.

I repeated the demonstration through Swagger UI, including document upload, search, full document retrieval, and a punctuation-only query that correctly returned HTTP 400. The observed results and automated verification logs are recorded in [EVIDENCE.md](EVIDENCE.md).

## Sample documents

I used ChatGPT to generate six fictional English and Bahasa Indonesia demonstration documents in `sample_documents/`. The automated-test fixtures were also AI-generated. I confirmed with the recruiter that AI-generated sample documents are acceptable for this submission, provided they demonstrate that the system works. I retained the samples and used them to verify ingestion, bilingual search, document retrieval, chunk offsets, and persistence.
