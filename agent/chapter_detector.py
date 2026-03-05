"""
Chapter Detector
Identifies chapter boundaries in text using multiple strategies:
1. TOC metadata from EPUB/PDF (highest priority — most reliable)
2. Regex matching for 'Chapter X', Roman numerals, bare numbers
3. Length-based fallback segmentation
"""

import re
from dataclasses import dataclass, asdict
from typing import List, Optional
import json


@dataclass
class Chapter:
    chapter_id: int
    title: str
    start_index: int
    end_index: int

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def text_length(self) -> int:
        return self.end_index - self.start_index


# ── TOC-based detection ──────────────────────────────────────

def detect_chapters_from_toc(text: str, toc) -> List[Chapter]:
    """
    Use embedded TOC metadata to split chapters.
    TOC entries come from the loader (EPUB or PDF metadata).

    Args:
        text: Full cleaned document text.
        toc: List of TocEntry objects with title and text_start fields.

    Returns:
        List of Chapter objects, or empty list if TOC is unusable.
    """
    if not toc:
        return []

    # Sort by text_start position
    sorted_toc = sorted(toc, key=lambda e: e.text_start)

    # Filter out front/back matter to find actual chapter content
    # Keep entries that look like chapters or named sections worth narrating
    _SKIP_TITLES = {
        "title page", "copyright", "contents", "table of contents",
        "other titles", "also by", "about the author", "about the publisher",
        "cover", "half title", "colophon", "acknowledgments",
        "index", "bibliography", "notes", "endnotes",
    }

    chapters = []
    chapter_num = 1

    for i, entry in enumerate(sorted_toc):
        title_lower = entry.title.lower().strip()

        # Skip front/back matter
        if title_lower in _SKIP_TITLES:
            continue

        # Determine end position: next TOC entry's start, or end of text
        end_pos = sorted_toc[i + 1].text_start if i + 1 < len(sorted_toc) else len(text)

        # Skip empty or trivially short sections (< 100 chars)
        section_length = end_pos - entry.text_start
        if section_length < 100:
            continue

        chapters.append(Chapter(
            chapter_id=chapter_num,
            title=entry.title.strip(),
            start_index=entry.text_start,
            end_index=end_pos,
        ))
        chapter_num += 1

    return chapters


# ── Regex-based detection ────────────────────────────────────

def detect_chapters_regex(text: str) -> List[Chapter]:
    """
    Detect chapter boundaries using regex patterns.
    Matches (in priority order):
    - 'Chapter 1', 'CHAPTER IV', 'Chapter One', 'CHAPTER 23: Title'
    - 'PART I', 'Part One'
    - Bare numbers on their own line (e.g., just "1" or "23")
    - Roman numerals on their own line (e.g., just "IV" or "XII")
    """
    # High-confidence patterns
    patterns_high = [
        # "Chapter 1" / "CHAPTER 1" / "Chapter 1: Some Title"
        (r"(?:^|\n)[ \t]*(chapter\s+\w+(?:[ \t]*[:.\ -—][ \t]*[^\n]*)?)[ \t]*(?:\n|$)", "chapter"),
        # "PART I" / "Part One"
        (r"(?:^|\n)[ \t]*(part\s+\w+(?:[ \t]*[:.\ -—][ \t]*[^\n]*)?)[ \t]*(?:\n|$)", "part"),
    ]

    # Lower-confidence patterns (bare numbers / roman numerals alone on a line)
    patterns_low = [
        # Bare number on its own line: "1", "23", etc.
        # Must be 1-3 digits, surrounded by blank lines or start/end
        (r"(?:^|\n\n)\s*(\d{1,3})\s*(?:\n\n|\n(?=[A-Z]))", "bare_num"),
        # Roman numeral on its own line: "IV", "XII", etc.
        (r"(?:^|\n\n)\s*([IVXLC]{1,6})\s*(?:\n\n|\n(?=[A-Z]))", "roman"),
    ]

    # Try high-confidence patterns first
    matches = []
    for pattern, ptype in patterns_high:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            matches.append((m.start(), m.group(1).strip(), ptype))

    # If high-confidence patterns found chapters, use them
    if matches:
        return _build_chapters_from_matches(matches, text)

    # Otherwise try low-confidence patterns
    for pattern, ptype in patterns_low:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            title = m.group(1).strip()
            # For bare numbers, validate it looks like a sequence
            if ptype == "bare_num":
                try:
                    num = int(title)
                    if num < 1 or num > 200:
                        continue
                except ValueError:
                    continue
            # For roman numerals, validate they're real roman numerals
            elif ptype == "roman":
                valid_roman = {
                    "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
                    "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX",
                    "XXI", "XXII", "XXIII", "XXIV", "XXV", "XXX", "XL", "L",
                }
                if title.upper() not in valid_roman:
                    continue
            matches.append((m.start(), title, ptype))

    if not matches:
        return []

    # Validate low-confidence matches: need at least 3 sequential matches
    # to be considered real chapters (avoids false positives)
    if len(matches) < 3:
        return []

    return _build_chapters_from_matches(matches, text)


def _build_chapters_from_matches(matches, text: str) -> List[Chapter]:
    """Build Chapter objects from a sorted list of (position, title, type) matches."""
    # Sort by position
    matches.sort(key=lambda x: x[0])

    chapters = []
    for i, (start_pos, title, ptype) in enumerate(matches):
        end_pos = matches[i + 1][0] if i + 1 < len(matches) else len(text)
        chapters.append(Chapter(
            chapter_id=i + 1,
            title=title,
            start_index=start_pos,
            end_index=end_pos,
        ))

    return chapters


# ── Fallback detection ────────────────────────────────────────

def detect_chapters_fallback(text: str, chunk_size: int = 5000) -> List[Chapter]:
    """
    Fallback: split text by approximate character count.
    Tries to split at paragraph boundaries near the target chunk_size.
    """
    if len(text) <= chunk_size:
        return [Chapter(
            chapter_id=1,
            title="Chapter One",
            start_index=0,
            end_index=len(text),
        )]

    chapters = []
    start = 0
    chapter_num = 1

    while start < len(text):
        # Target end position
        target_end = min(start + chunk_size, len(text))

        if target_end >= len(text):
            # Last chapter — take the rest
            end = len(text)
        else:
            # Try to find a paragraph break near the target
            search_window = text[target_end - 500: target_end + 500]
            para_break = search_window.rfind("\n\n")

            if para_break != -1:
                end = (target_end - 500) + para_break + 2
            else:
                # No paragraph break found, try sentence break
                sentence_break = search_window.rfind(". ")
                if sentence_break != -1:
                    end = (target_end - 500) + sentence_break + 2
                else:
                    end = target_end

        chapters.append(Chapter(
            chapter_id=chapter_num,
            title=f"Chapter {chapter_num}",
            start_index=start,
            end_index=end,
        ))

        start = end
        chapter_num += 1

    return chapters


# ── Main entry point ─────────────────────────────────────────

def detect_chapters(
    text: str,
    mode: str = "auto",
    fallback_size: int = 5000,
    toc=None,
) -> List[Chapter]:
    """
    Main chapter detection entry point.

    Args:
        text: Full cleaned document text.
        mode: Detection mode — 'auto', 'regex', 'fallback', or 'none'.
        fallback_size: Character count for fallback chapter splits.
        toc: Optional list of TocEntry objects from the loader.

    Returns:
        List of Chapter objects with boundaries.
    """
    if mode == "none":
        # Treat entire document as one chapter
        return [Chapter(
            chapter_id=1,
            title="Full Document",
            start_index=0,
            end_index=len(text),
        )]

    if mode == "regex":
        chapters = detect_chapters_regex(text)
        if chapters:
            return chapters
        return detect_chapters_fallback(text, fallback_size)

    if mode == "fallback":
        return detect_chapters_fallback(text, fallback_size)

    # mode == "auto": try TOC first, then regex, then fallback
    # 1. TOC-based (most reliable)
    if toc:
        chapters = detect_chapters_from_toc(text, toc)
        if chapters:
            return chapters

    # 2. Regex-based
    chapters = detect_chapters_regex(text)
    if chapters:
        return chapters

    # 3. Fallback
    return detect_chapters_fallback(text, fallback_size)


def save_chapters_metadata(chapters: List[Chapter], output_path: str):
    """Save chapter metadata to a JSON file for inspection."""
    data = [ch.to_dict() for ch in chapters]
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
