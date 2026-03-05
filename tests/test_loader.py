"""
Unit tests for the loader module.
Run: pytest tests/test_loader.py -v

Note: PDF and EPUB tests require sample files. These tests focus on
the TXT loader and data structures.
"""

import os
import pytest
import tempfile
from agent.loader import (
    TocEntry,
    LoadResult,
    load_txt,
    load_document,
)


# ════════════════════════════════════════════════════════════
#  DATA STRUCTURES
# ════════════════════════════════════════════════════════════


class TestTocEntry:
    def test_creation(self):
        entry = TocEntry(title="Chapter 1", text_start=0)
        assert entry.title == "Chapter 1"
        assert entry.text_start == 0

    def test_sorting(self):
        entries = [
            TocEntry(title="Ch 3", text_start=300),
            TocEntry(title="Ch 1", text_start=100),
            TocEntry(title="Ch 2", text_start=200),
        ]
        sorted_entries = sorted(entries, key=lambda e: e.text_start)
        assert sorted_entries[0].title == "Ch 1"
        assert sorted_entries[2].title == "Ch 3"


class TestLoadResult:
    def test_default_values(self):
        result = LoadResult(text="hello")
        assert result.text == "hello"
        assert result.toc == []
        assert result.source_format == "txt"

    def test_with_toc(self):
        toc = [TocEntry(title="Ch 1", text_start=0)]
        result = LoadResult(text="content", toc=toc, source_format="epub")
        assert len(result.toc) == 1
        assert result.source_format == "epub"


# ════════════════════════════════════════════════════════════
#  TXT LOADER
# ════════════════════════════════════════════════════════════


class TestTxtLoader:
    def test_loads_txt_file(self, tmp_path):
        txt_file = tmp_path / "test.txt"
        txt_file.write_text("Hello, world!\n\nSecond paragraph.", encoding="utf-8")
        result = load_txt(str(txt_file))
        assert "Hello, world" in result.text
        assert "Second paragraph" in result.text
        assert result.source_format == "txt"
        assert result.toc == []

    def test_cleans_text(self, tmp_path):
        txt_file = tmp_path / "test.txt"
        txt_file.write_text("  42  \nActual content.", encoding="utf-8")
        result = load_txt(str(txt_file))
        # Page number should be removed by cleaner
        assert result.text.strip() == "Actual content."


# ════════════════════════════════════════════════════════════
#  AUTO-DETECT LOADER
# ════════════════════════════════════════════════════════════


class TestLoadDocument:
    def test_detects_txt(self, tmp_path):
        txt_file = tmp_path / "book.txt"
        txt_file.write_text("Some book content.", encoding="utf-8")
        result = load_document(str(txt_file))
        assert result.source_format == "txt"

    def test_unsupported_format(self, tmp_path):
        bad_file = tmp_path / "book.docx"
        bad_file.write_text("content")
        with pytest.raises(ValueError, match="Unsupported file format"):
            load_document(str(bad_file))

    def test_missing_file(self):
        with pytest.raises(Exception):  # FileNotFoundError
            load_document("nonexistent_file.txt")
