import re
from collections.abc import Iterator
from dataclasses import dataclass

PARAGRAPH_BREAK = re.compile(r"\r?\n[^\S\r\n]*\r?\n")
SENTENCE_END = re.compile(r"[.!?…](?=\s)")
WHITESPACE = re.compile(r"\s")
NON_WHITESPACE = re.compile(r"\S")


@dataclass(frozen=True)
class Chunk:
    text: str
    start_offset: int
    end_offset: int


def iter_chunks(text: str, size: int, overlap: int) -> Iterator[Chunk]:
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError("Chunk size must be positive and overlap must be in [0, size).")

    start = 0
    while first_character := NON_WHITESPACE.search(text, start):
        start = first_character.start()
        limit = min(start + size, len(text))
        end = limit

        if limit < len(text):
            earliest = start + max(size // 2, overlap + 1)
            for boundary in (PARAGRAPH_BREAK, SENTENCE_END, WHITESPACE):
                # Match only within the window, with one extra character for lookahead.
                candidate = None
                for match in boundary.finditer(text, start, limit + 1):
                    if earliest <= match.end() <= limit:
                        candidate = match.end()
                if candidate is not None:
                    end = candidate
                    break

            if end == limit and not (text[limit - 1].isspace() or text[limit].isspace()):
                # Prefer an earlier word boundary to breaking a word at the size limit.
                split = limit
                while split > start and not text[split - 1].isspace():
                    split -= 1
                if split > start:
                    end = split

        content = text[start:end].rstrip()
        yield Chunk(content, start, start + len(content))
        if end == len(text):
            break

        next_start = max(start + 1, end - overlap)
        if not text[next_start - 1].isspace():
            # Shorten the overlap if it starts mid-word. Only skip covered characters.
            boundary = WHITESPACE.search(text, next_start, end + 1)
            if boundary is not None:
                next_start = boundary.start()
        start = next_start
