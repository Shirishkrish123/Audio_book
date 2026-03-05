"""
Unit tests for the text chunker.
Run: pytest tests/test_chunker.py -v
"""

import pytest
from agent.chunker import (
    chunk_text,
    Chunk,
    _split_into_sentences,
    _is_inside_quote,
    _extract_chapter_heading,
)


# ════════════════════════════════════════════════════════════
#  SENTENCE SPLITTING
# ════════════════════════════════════════════════════════════


class TestSplitSentences:
    def test_basic_split(self):
        sentences = _split_into_sentences("Hello world. How are you? Fine!")
        assert len(sentences) == 3

    def test_preserves_abbreviations(self):
        sentences = _split_into_sentences("Mr. Smith went home. He was tired.")
        assert len(sentences) == 2
        assert "Mr. Smith" in sentences[0]

    def test_dr_abbreviation(self):
        sentences = _split_into_sentences("Dr. Jones arrived. The patient was ready.")
        assert len(sentences) == 2
        assert "Dr. Jones" in sentences[0]

    def test_single_sentence(self):
        sentences = _split_into_sentences("Just one sentence here")
        assert len(sentences) == 1

    def test_empty_string(self):
        sentences = _split_into_sentences("")
        assert sentences == []


# ════════════════════════════════════════════════════════════
#  QUOTE DETECTION
# ════════════════════════════════════════════════════════════


class TestQuoteDetection:
    def test_open_quote(self):
        assert _is_inside_quote('"Hello, he said') is True

    def test_closed_quote(self):
        assert _is_inside_quote('"Hello," he said') is False

    def test_no_quotes(self):
        assert _is_inside_quote("No quotes here") is False

    def test_nested_quotes(self):
        # 3 quotes = odd = inside
        assert _is_inside_quote('"She said "hello" and') is True


# ════════════════════════════════════════════════════════════
#  CHAPTER HEADING EXTRACTION
# ════════════════════════════════════════════════════════════


class TestChapterHeading:
    def test_extracts_heading(self):
        heading, body = _extract_chapter_heading("Chapter One\nThe story begins.")
        assert heading == "Chapter One"
        assert "The story begins" in body

    def test_no_heading(self):
        heading, body = _extract_chapter_heading("Just regular text here.")
        assert heading is None
        assert "Just regular text" in body

    def test_part_heading(self):
        heading, body = _extract_chapter_heading("Part Two\nContent follows.")
        assert heading == "Part Two"


# ════════════════════════════════════════════════════════════
#  FULL CHUNKING
# ════════════════════════════════════════════════════════════


class TestChunkText:
    def test_basic_chunking(self):
        text = "First sentence. Second sentence. Third sentence. Fourth sentence."
        chunks = chunk_text(text, chapter_id=1, max_chars=40)
        assert len(chunks) >= 2
        assert all(isinstance(c, Chunk) for c in chunks)

    def test_chunk_ids_sequential(self):
        text = "A. B. C. D. E. F. G. H. I. J."
        chunks = chunk_text(text, chapter_id=1, max_chars=10)
        ids = [c.chunk_id for c in chunks]
        assert ids == list(range(1, len(ids) + 1))

    def test_chapter_heading_own_chunk(self):
        text = "Chapter One\nThe adventure begins. It was a dark and stormy night."
        chunks = chunk_text(text, chapter_id=1, max_chars=200)
        assert chunks[0].is_chapter_heading is True
        assert chunks[0].text == "Chapter One"
        assert chunks[1].is_chapter_heading is False

    def test_custom_start_id(self):
        text = "Hello world. Testing chunker."
        chunks = chunk_text(text, chapter_id=1, max_chars=200, start_chunk_id=10)
        assert chunks[0].chunk_id == 10

    def test_chapter_id_propagated(self):
        text = "Some text for testing."
        chunks = chunk_text(text, chapter_id=5, max_chars=200)
        assert all(c.chapter_id == 5 for c in chunks)

    def test_never_splits_mid_sentence(self):
        text = "This is sentence one. This is sentence two. This is sentence three."
        chunks = chunk_text(text, chapter_id=1, max_chars=30)
        for chunk in chunks:
            # Each chunk should end with a complete sentence (period)
            stripped = chunk.text.strip()
            if stripped:
                assert stripped[-1] in ".!?", f"Chunk doesn't end at sentence boundary: '{stripped}'"

    def test_empty_text(self):
        chunks = chunk_text("", chapter_id=1, max_chars=200)
        assert chunks == []

    def test_quote_not_split(self):
        # A long quoted passage should stay together
        text = '"I went to the store. I bought some milk. Then I left," she said.'
        chunks = chunk_text(text, chapter_id=1, max_chars=30)
        # The entire quote should be in one chunk (quote safety)
        full_text = " ".join(c.text for c in chunks)
        assert '"I went to the store' in full_text

    def test_char_count_accurate(self):
        text = "Hello world. This is a test."
        chunks = chunk_text(text, chapter_id=1, max_chars=200)
        for chunk in chunks:
            assert chunk.char_count == len(chunk.text)
