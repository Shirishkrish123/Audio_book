"""
Document Loaders
Supports TXT, PDF (via PyMuPDF), and EPUB (via ebooklib).
Each loader extracts raw text and passes it through the cleaner.

Returns a LoadResult containing both the cleaned text and any
TOC (Table of Contents) metadata found in the document.
"""

import os
from dataclasses import dataclass, field
from typing import List, Optional

import fitz  # PyMuPDF
from ebooklib import epub
from lxml import etree

from agent.cleaner import clean_text


@dataclass
class TocEntry:
    """A single entry from the document's Table of Contents."""
    title: str          # e.g. "Chapter 1", "Foreword"
    text_start: int     # character offset in the full cleaned text


@dataclass
class LoadResult:
    """Result from loading a document — text plus optional TOC metadata."""
    text: str
    toc: List[TocEntry] = field(default_factory=list)
    source_format: str = "txt"


def _extract_epub_text_lxml(item) -> Optional[str]:
    """Extract plain text from an EPUB HTML item using lxml (handles XML declarations)."""
    try:
        content = item.get_content()  # bytes
        tree = etree.fromstring(content)

        texts = []
        for element in tree.iter():
            if element.text and element.text.strip():
                texts.append(element.text.strip())
            if element.tail and element.tail.strip():
                texts.append(element.tail.strip())

        return "\n".join(t for t in texts if t)
    except Exception:
        # Fallback: try decoding and stripping tags manually
        try:
            raw = item.get_content()
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="replace")
            # Crude tag stripping as last resort
            import re
            text = re.sub(r"<[^>]+>", " ", raw)
            text = re.sub(r"\s+", " ", text).strip()
            return text if text else None
        except Exception:
            return None


def load_txt(path: str) -> LoadResult:
    """Load and clean a plain text file."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"TXT file not found: {path}")

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        raw = f.read()

    return LoadResult(text=clean_text(raw), toc=[], source_format="txt")


def load_pdf(path: str) -> LoadResult:
    """
    Load and clean text from a PDF file using PyMuPDF.
    Extracts text page-by-page and builds TOC from PDF metadata.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"PDF file not found: {path}")

    doc = fitz.open(path)
    pages = []
    page_offsets = []   # page_offsets[i] = char offset where page i starts
    cumulative = 0

    for page_num in range(len(doc)):
        page_offsets.append(cumulative)
        page = doc.load_page(page_num)
        text = page.get_text("text")
        if text and text.strip():
            pages.append(text)
            cumulative += len(text) + 2  # +2 for "\n\n" join separator
        else:
            pages.append("")
            cumulative += 2

    # Extract TOC from PDF metadata
    # get_toc() returns: [[level, title, page_number, ...], ...]
    raw_toc = doc.get_toc()
    doc.close()

    raw = "\n\n".join(pages)
    cleaned = clean_text(raw)

    # Build TocEntry list from PDF TOC
    # We need to map raw text offsets to cleaned text offsets.
    # Approximate: compute ratio of cleaned length to raw length.
    toc_entries = []
    if raw_toc:
        ratio = len(cleaned) / max(len(raw), 1)
        for entry in raw_toc:
            level, title, page_num = entry[0], entry[1], entry[2]
            # Only use top-level entries (level 1) for chapter splitting
            if level > 2:
                continue
            # page_num is 1-indexed in some PDFs, 0-indexed in others
            page_idx = max(0, page_num - 1)
            if page_idx < len(page_offsets):
                raw_offset = page_offsets[page_idx]
                # Approximate cleaned offset using ratio
                approx_offset = int(raw_offset * ratio)
                approx_offset = min(approx_offset, len(cleaned))
                toc_entries.append(TocEntry(
                    title=title.strip(),
                    text_start=approx_offset,
                ))

    return LoadResult(text=cleaned, toc=toc_entries, source_format="pdf")


def load_epub(path: str) -> LoadResult:
    """
    Load and clean text from an EPUB file.
    Extracts text from all document items in spine order
    and builds TOC from EPUB metadata.

    Cleans each section individually so character offsets are exact.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"EPUB file not found: {path}")

    book = epub.read_epub(path)

    # Build spine-ordered text, cleaning each section individually
    # so we can track EXACT character offsets in the final text.
    spine_ids = [item_id for item_id, _ in book.spine]
    items_by_id = {item.get_id(): item for item in book.get_items()}

    cleaned_sections = []       # list of cleaned text per spine item
    section_offsets = {}        # spine_item_id -> exact char offset in final text
    filename_to_spine_id = {}   # filename -> spine_item_id for TOC matching
    separator = "\n\n"

    cumulative = 0
    for item_id in spine_ids:
        item = items_by_id.get(item_id)
        if item is None:
            continue

        # Record offset BEFORE adding this section's text
        section_offsets[item_id] = cumulative
        item_name = item.get_name()
        filename_to_spine_id[item_name] = item_id

        raw_text = _extract_epub_text_lxml(item)
        if raw_text and raw_text.strip():
            cleaned = clean_text(raw_text)
            cleaned_sections.append(cleaned)
            cumulative += len(cleaned) + len(separator)
        else:
            cleaned_sections.append("")
            cumulative += len(separator)

    # Fallback: if spine gave nothing, try all document items
    if not any(s.strip() for s in cleaned_sections):
        cleaned_sections = []
        cumulative = 0
        for item in book.get_items_of_type(9):  # ITEM_DOCUMENT = 9
            raw_text = _extract_epub_text_lxml(item)
            if raw_text and raw_text.strip():
                cleaned = clean_text(raw_text)
                cleaned_sections.append(cleaned)
                cumulative += len(cleaned) + len(separator)

    final_text = separator.join(cleaned_sections)

    # Build TOC entries from EPUB metadata with exact offsets
    toc_entries = []

    def _flatten_toc(toc_items):
        """Flatten nested EPUB TOC into a list of (title, href) tuples."""
        result = []
        for item in toc_items:
            if isinstance(item, tuple):
                section, children = item
                result.append((section.title, section.href))
                result.extend(_flatten_toc(children))
            else:
                result.append((item.title, item.href))
        return result

    flat_toc = _flatten_toc(book.toc)

    for title, href in flat_toc:
        # href looks like "text/part0006.html#anchor" — extract the file part
        file_part = href.split("#")[0] if "#" in href else href

        # Find the matching spine item — exact offset, no ratio needed
        matched_id = filename_to_spine_id.get(file_part)
        if matched_id and matched_id in section_offsets:
            offset = section_offsets[matched_id]
            offset = min(offset, len(final_text))
            toc_entries.append(TocEntry(
                title=title.strip(),
                text_start=offset,
            ))

    return LoadResult(text=final_text, toc=toc_entries, source_format="epub")


def load_document(path: str) -> LoadResult:
    """
    Auto-detect file format and load document.
    Returns LoadResult with cleaned text and TOC metadata.
    """
    ext = os.path.splitext(path)[1].lower()

    if ext == ".txt":
        return load_txt(path)
    elif ext == ".pdf":
        return load_pdf(path)
    elif ext == ".epub":
        return load_epub(path)
    else:
        raise ValueError(
            f"Unsupported file format: '{ext}'. "
            f"Supported formats: .txt, .pdf, .epub"
        )
