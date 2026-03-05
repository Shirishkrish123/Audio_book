"""
Unit tests for the chapter detector.
Run: pytest tests/test_chapter_detector.py -v
"""

import pytest
from agent.chapter_detector import (
    Chapter,
    detect_chapters,
    detect_chapters_from_toc,
    detect_chapters_regex,
    detect_chapters_fallback,
    _build_chapters_from_matches,
)
from agent.loader import TocEntry


# ════════════════════════════════════════════════════════════
#  TOC-BASED DETECTION
# ════════════════════════════════════════════════════════════


class TestTocDetection:
    def test_basic_toc(self):
        text = "A" * 500 + "B" * 500
        toc = [
            TocEntry(title="Chapter 1", text_start=0),
            TocEntry(title="Chapter 2", text_start=500),
        ]
        chapters = detect_chapters_from_toc(text, toc)
        assert len(chapters) == 2
        assert chapters[0].title == "Chapter 1"
        assert chapters[0].start_index == 0
        assert chapters[0].end_index == 500
        assert chapters[1].end_index == 1000

    def test_filters_front_matter(self):
        text = "X" * 1000
        toc = [
            TocEntry(title="Copyright", text_start=0),
            TocEntry(title="Title Page", text_start=100),
            TocEntry(title="Chapter 1", text_start=200),
        ]
        chapters = detect_chapters_from_toc(text, toc)
        assert len(chapters) == 1
        assert chapters[0].title == "Chapter 1"

    def test_skips_short_sections(self):
        text = "X" * 1000
        toc = [
            TocEntry(title="Preface", text_start=0),
            TocEntry(title="Chapter 1", text_start=50),  # Only 50 chars
            TocEntry(title="Chapter 2", text_start=200),
        ]
        chapters = detect_chapters_from_toc(text, toc)
        # Preface has 50 chars (skipped), Chapter 1 has 150 chars (kept)
        assert all(ch.text_length >= 100 for ch in chapters)

    def test_empty_toc(self):
        assert detect_chapters_from_toc("some text", []) == []

    def test_none_toc(self):
        assert detect_chapters_from_toc("some text", None) == []

    def test_chapter_ids_sequential(self):
        text = "X" * 1000
        toc = [
            TocEntry(title="Copyright", text_start=0),
            TocEntry(title="Chapter A", text_start=200),
            TocEntry(title="Chapter B", text_start=500),
            TocEntry(title="Chapter C", text_start=800),
        ]
        chapters = detect_chapters_from_toc(text, toc)
        ids = [ch.chapter_id for ch in chapters]
        assert ids == list(range(1, len(ids) + 1))


# ════════════════════════════════════════════════════════════
#  REGEX-BASED DETECTION
# ════════════════════════════════════════════════════════════


class TestRegexDetection:
    def test_matches_chapter_n(self):
        text = "Intro text about the book.\n\nChapter 1\n\nThe story begins here with content.\n\nChapter 2\n\nMore content follows here."
        chapters = detect_chapters_regex(text)
        assert len(chapters) == 2
        assert "Chapter 1" in chapters[0].title

    def test_matches_uppercase_chapter(self):
        text = "Start of text.\n\nCHAPTER ONE\n\nContent of first chapter.\n\nCHAPTER TWO\n\nMore content here."
        chapters = detect_chapters_regex(text)
        assert len(chapters) == 2

    def test_matches_parts(self):
        text = "Start of text.\n\nPart One\n\nContent of first part.\n\nPart Two\n\nMore content here."
        chapters = detect_chapters_regex(text)
        assert len(chapters) == 2

    def test_no_matches_returns_empty(self):
        text = "Just a regular paragraph with no chapter markers at all."
        chapters = detect_chapters_regex(text)
        assert chapters == []

    def test_bare_numbers_need_3_matches(self):
        # Only 2 bare numbers — not enough confidence
        text = "Start.\n\n1\n\nContent.\n\n2\n\nMore."
        chapters = detect_chapters_regex(text)
        assert chapters == []  # < 3 matches, rejected


# ════════════════════════════════════════════════════════════
#  FALLBACK DETECTION
# ════════════════════════════════════════════════════════════


class TestFallbackDetection:
    def test_short_text_single_chapter(self):
        text = "Short text."
        chapters = detect_chapters_fallback(text, chunk_size=5000)
        assert len(chapters) == 1
        assert chapters[0].start_index == 0
        assert chapters[0].end_index == len(text)

    def test_splits_long_text(self):
        text = ("Sentence. " * 100 + "\n\n") * 20  # ~22000 chars
        chapters = detect_chapters_fallback(text, chunk_size=5000)
        assert len(chapters) >= 3

    def test_no_gaps_or_overlaps(self):
        text = "Word. " * 2000
        chapters = detect_chapters_fallback(text, chunk_size=3000)
        # Verify chapters cover entire text without gaps
        for i in range(len(chapters) - 1):
            assert chapters[i].end_index == chapters[i + 1].start_index
        assert chapters[0].start_index == 0
        assert chapters[-1].end_index == len(text)


# ════════════════════════════════════════════════════════════
#  MAIN ENTRY POINT
# ════════════════════════════════════════════════════════════


class TestDetectChapters:
    def test_auto_mode_uses_toc(self):
        text = "A" * 500 + "B" * 500
        toc = [
            TocEntry(title="Ch 1", text_start=0),
            TocEntry(title="Ch 2", text_start=500),
        ]
        chapters = detect_chapters(text, mode="auto", toc=toc)
        assert len(chapters) == 2
        assert chapters[0].title == "Ch 1"

    def test_none_mode_returns_single(self):
        text = "Any text here, doesn't matter."
        chapters = detect_chapters(text, mode="none")
        assert len(chapters) == 1
        assert chapters[0].title == "Full Document"
        assert chapters[0].start_index == 0
        assert chapters[0].end_index == len(text)

    def test_fallback_mode(self):
        text = "X" * 15000
        chapters = detect_chapters(text, mode="fallback", fallback_size=5000)
        assert len(chapters) >= 2

    def test_auto_falls_through_to_fallback(self):
        # No TOC, no regex matches → should use fallback
        text = "Just regular text. " * 500
        chapters = detect_chapters(text, mode="auto")
        assert len(chapters) >= 1


# ════════════════════════════════════════════════════════════
#  CHAPTER DATA CLASS
# ════════════════════════════════════════════════════════════


class TestChapterDataclass:
    def test_text_length_property(self):
        ch = Chapter(chapter_id=1, title="Test", start_index=100, end_index=500)
        assert ch.text_length == 400

    def test_to_dict(self):
        ch = Chapter(chapter_id=1, title="Test", start_index=0, end_index=100)
        d = ch.to_dict()
        assert d["chapter_id"] == 1
        assert d["title"] == "Test"
        assert "start_index" in d
        assert "end_index" in d
