"""
Unit tests for the Audiobook Generator pipeline.
Run: pytest tests/ -v
"""

import os
import pytest
from agent.cleaner import (
    clean_text,
    remove_page_numbers,
    remove_headers_footers,
    fix_line_breaks,
    normalize_whitespace,
    normalize_quotes,
    convert_bullets,
    normalize_chapter_headings,
)


# ════════════════════════════════════════════════════════════
#  CLEANER TESTS
# ════════════════════════════════════════════════════════════


class TestRemovePageNumbers:
    def test_removes_standalone_numbers(self):
        text = "Some text\n  42  \nMore text"
        assert "42" not in remove_page_numbers(text)

    def test_keeps_numbers_in_sentences(self):
        text = "He was 42 years old."
        assert "42" in remove_page_numbers(text)

    def test_removes_multidigit_page_numbers(self):
        text = "End of page\n 123 \nStart of next"
        result = remove_page_numbers(text)
        assert "123" not in result
        assert "End of page" in result


class TestRemoveHeadersFooters:
    def test_removes_short_uppercase_lines(self):
        text = "SOME HEADER\nActual paragraph text here."
        result = remove_headers_footers(text)
        assert "SOME HEADER" not in result
        assert "Actual paragraph" in result

    def test_keeps_chapter_headings(self):
        text = "CHAPTER ONE\nIt was a dark and stormy night."
        result = remove_headers_footers(text)
        assert "CHAPTER ONE" in result

    def test_keeps_long_uppercase_lines(self):
        text = "THIS IS A VERY LONG UPPERCASE LINE THAT IS PROBABLY ACTUAL CONTENT AND NOT A HEADER\nMore text."
        result = remove_headers_footers(text)
        assert "THIS IS A VERY LONG" in result


class TestFixLineBreaks:
    def test_fixes_hyphenated_breaks(self):
        assert "reason" in fix_line_breaks("rea-\nson")

    def test_joins_mid_sentence_wraps(self):
        result = fix_line_breaks("the quick brown\nfox jumps")
        assert "brown fox" in result

    def test_preserves_paragraph_breaks(self):
        text = "End of paragraph.\n\nStart of new paragraph."
        result = fix_line_breaks(text)
        assert "\n\n" in result


class TestNormalizeWhitespace:
    def test_collapses_multiple_blanks(self):
        text = "Line 1\n\n\n\n\nLine 2"
        result = normalize_whitespace(text)
        assert result == "Line 1\n\nLine 2"

    def test_collapses_spaces(self):
        text = "Too   many    spaces"
        result = normalize_whitespace(text)
        assert result == "Too many spaces"

    def test_trims_lines(self):
        text = "  leading and trailing  "
        result = normalize_whitespace(text)
        assert result == "leading and trailing"


class TestNormalizeQuotes:
    def test_smart_double_quotes(self):
        result = normalize_quotes("\u201cHello\u201d")
        assert result == '"Hello"'

    def test_smart_single_quotes(self):
        result = normalize_quotes("\u2018it\u2019s\u2019")
        assert result == "'it's'"

    def test_em_dash(self):
        result = normalize_quotes("word\u2014word")
        assert "—" in result

    def test_ellipsis(self):
        result = normalize_quotes("wait\u2026")
        assert result == "wait..."


class TestConvertBullets:
    def test_removes_bullet_chars(self):
        text = "• Item one\n● Item two\n○ Item three"
        result = convert_bullets(text)
        assert "•" not in result
        assert "Item one" in result


class TestNormalizeChapterHeadings:
    def test_number_to_word(self):
        result = normalize_chapter_headings("Chapter 3")
        assert "Chapter Three" in result

    def test_uppercase_chapter(self):
        result = normalize_chapter_headings("CHAPTER 5")
        assert "Chapter Five" in result

    def test_roman_numeral(self):
        result = normalize_chapter_headings("Chapter IV")
        assert "Chapter Four" in result

    def test_preserves_surrounding_text(self):
        result = normalize_chapter_headings("Before\nChapter 1\nAfter")
        assert "Before" in result
        assert "After" in result


class TestCleanTextPipeline:
    def test_full_pipeline(self):
        raw = "  42  \nChapter 3\n\u201cHello,\u201d she said.\n\n\n\nMore text."
        result = clean_text(raw)
        assert "Chapter Three" in result
        assert '"Hello,"' in result
        assert "\n\n\n" not in result

    def test_empty_input(self):
        assert clean_text("") == ""

    def test_only_whitespace(self):
        assert clean_text("   \n\n  ") == ""
