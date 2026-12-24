import re

import pytest

from app.chunking import Chunk, iter_chunks


@pytest.mark.parametrize("text", ["", " \n\r\t\u00a0"])
def test_no_empty_chunks(text: str) -> None:
    assert list(iter_chunks(text, 16, 4)) == []


@pytest.mark.parametrize("text", ["Kopi pagi ☕", "x" * 16])
def test_short_or_exact_size_uses_one_chunk(text: str) -> None:
    assert list(iter_chunks(text, 16, 4)) == [Chunk(text, 0, len(text))]


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_paragraph_boundary_takes_precedence(newline: str) -> None:
    paragraph = "Pengajuan cuti diajukan lebih awal."
    text = paragraph + newline * 2 + "Kirim pemberitahuan. Sertakan jadwal pengganti untuk tim."
    assert list(iter_chunks(text, 57, 4))[0] == Chunk(paragraph, 0, len(paragraph))


def test_sentence_then_whitespace_boundary() -> None:
    assert next(iter_chunks("First line. Next sentence is long.", 19, 2)).text == "First line."
    assert next(iter_chunks("First line ends with words", 14, 2)).text == "First line"


def test_overlap_moves_forward_to_a_whole_word() -> None:
    text = "red green blue amber gold"
    assert list(iter_chunks(text, 15, 7)) == [
        Chunk("red green blue", 0, 14),
        Chunk("blue amber gold", 10, 25),
    ]


def test_early_word_boundary_makes_progress_with_large_overlap() -> None:
    text = "Kopi reimbursement kembali besok."
    assert list(iter_chunks(text, 16, 15)) == [
        Chunk("Kopi", 0, 4),
        Chunk("reimbursement", 5, 18),
        Chunk("kembali besok.", 19, 33),
    ]


def test_hard_boundary_and_overlap_for_one_long_word() -> None:
    text = "a" * 50
    chunks = list(iter_chunks(text, 20, 5))
    assert [(chunk.start_offset, chunk.end_offset) for chunk in chunks] == [(0, 20), (15, 35), (30, 50)]


@pytest.mark.parametrize("text", [
    "Pengajuan cuti ☕. Cuti besok.\r\n\r\n" * 20,
    " \t" * 1000 + "🙂 café" + "\n " * 1000 + "akhir",
    "identik identik\n\n" * 10,
    "é" * 120,
])
@pytest.mark.parametrize(("size", "overlap"), [(1, 0), (17, 5), (40, 39), (800, 120)])
def test_offsets_preserve_all_meaningful_characters(text: str, size: int, overlap: int) -> None:
    chunks = list(iter_chunks(text, size, overlap))
    assert chunks == list(iter_chunks(text, size, overlap))
    for chunk in chunks:
        assert 0 <= chunk.start_offset < chunk.end_offset <= len(text)
        assert chunk.text == text[chunk.start_offset:chunk.end_offset]
        assert chunk.text.strip()
        assert len(chunk.text) <= size
    assert all(a.start_offset < b.start_offset for a, b in zip(chunks, chunks[1:]))
    covered = {i for chunk in chunks for i in range(chunk.start_offset, chunk.end_offset)}
    assert all(match.start() in covered for match in re.finditer(r"\S", text))


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (-1, 0), (8, -1), (8, 8), (8, 10)])
def test_rejects_invalid_configuration(size: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        list(iter_chunks("content", size, overlap))
