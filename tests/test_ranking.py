from io import BytesIO

import pytest

from app.config import Settings
from app.database import Database
from app.indexing import ingest_files
from app.search import search


@pytest.fixture
def corpus(database: Database, settings: Settings) -> Database:
    documents = {
        "passing.txt": "Payroll details are stored elsewhere with reimbursement as a related topic.",
        "matching.txt": "Reimbursement reimbursement reimbursement for rail tickets.",
        "cuti.txt": "Pengajuan cuti tahunan melalui portal internal.",
        "cafe.txt": "Café supplies and reimbursement.",
        "terms.txt": "OR and NOT appear as ordinary terms in this sentence.",
    }
    ingest_files(database, settings, [
        (name, BytesIO(content.encode("utf-8"))) for name, content in documents.items()
    ])
    return database


def test_native_bm25_ranks_and_limits(corpus: Database, settings: Settings) -> None:
    response = search(corpus, settings, "reimbursement", 3)
    assert response.count == 3
    assert response.results[0].file_name == "matching.txt"
    scores = [item.score for item in response.results]
    assert scores[0] > scores[-1] > 0
    assert scores == sorted(scores, reverse=True)
    assert search(corpus, settings, "reimbursement", 1).results == response.results[:1]


@pytest.mark.parametrize(("query", "expected"), [
    ("  PENGAJUAN,\n     CUTI  ", {"cuti.txt"}),
    ("Cafe", {"cafe.txt"}),
    ("(cuti) 'rail-tickets' \"reimbursement\"*", {"cuti.txt", "passing.txt", "matching.txt", "cafe.txt"}),
    ("OR NOT", {"terms.txt"}),
    ("NEAR(cuti reimbursement)", {"cuti.txt", "passing.txt", "matching.txt", "cafe.txt"}),
    ("x' ); DROP TABLE chunks; --", set()),
    ("reimburs*", set()),
    ("unmatched phrase", set()),
])
def test_input_is_literal_and_multi_term_queries_match_any_term(
    corpus: Database, settings: Settings, query: str, expected: set[str],
) -> None:
    result = search(corpus, settings, query, 50)
    assert result.query == query.strip()
    assert {item.file_name for item in result.results} == expected


def test_equal_scores_tie_break_in_chunk_id_order(database: Database, settings: Settings) -> None:
    ingest_files(database, settings, [
        ("first.txt", BytesIO(b"cuti satu")),
        ("second.txt", BytesIO(b"cuti dua")),
    ])
    first, second = search(database, settings, "cuti", None).results
    assert first.score == second.score
    assert first.chunk_id < second.chunk_id
    assert first.file_name == "first.txt"


@pytest.mark.parametrize(("content", "size", "overlap", "word", "fragment"), [
    ("Please upload reimbursement receipts before Friday.", 29, 6, "reimbursement", "ement"),
    ("Silakan lakukan pengajuan cuti sebelum Jumat.", 27, 5, "pengajuan", "juan"),
    ("Kopi reimbursement kembali besok.", 16, 4, "reimbursement", "reimburseme"),
])
def test_chunk_boundaries_do_not_index_fragments_of_words_that_fit(
    database: Database, settings: Settings, content: str, size: int, overlap: int, word: str, fragment: str,
) -> None:
    settings = settings.model_copy(update={"chunk_size": size, "chunk_overlap": overlap})
    ingest = ingest_files(database, settings, [("sample.txt", BytesIO(content.encode("utf-8")))])

    assert ingest.chunks_indexed > 1
    assert search(database, settings, fragment, None).results == []
    result = search(database, settings, word, None)
    assert result.count > 0
    assert all(hit.snippet == content[hit.start_offset:hit.end_offset] for hit in result.results)
