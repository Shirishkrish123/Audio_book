"""
Smart Chunking Engine
Splits chapter text into TTS-optimized chunks that preserve
sentence integrity, respect dialogue boundaries, and target
20-40 seconds of audio per chunk.
"""

import re
from dataclasses import dataclass, asdict
from typing import List


@dataclass
class Chunk:
    chunk_id: int
    chapter_id: int
    text: str
    char_count: int
    is_chapter_heading: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


# Regex to detect chapter heading lines
_CHAPTER_HEADING_RE = re.compile(
    r'^\s*(chapter\s+\w+[^\n]*|part\s+\w+[^\n]*)\s*$',
    re.IGNORECASE | re.MULTILINE,
)


def _split_into_sentences(text: str) -> List[str]:
    """
    Split text into sentences, respecting:
    - Standard sentence endings (.!?)
    - Abbreviations (Mr., Mrs., Dr., etc.)
    - Quoted speech boundaries
    """
    # Protect common abbreviations from being split
    protected = text
    abbreviations = [
        "Mr.", "Mrs.", "Ms.", "Dr.", "Prof.", "Sr.", "Jr.",
        "St.", "Ave.", "Blvd.", "Dept.", "Est.", "Fig.",
        "Inc.", "Ltd.", "Gen.", "Gov.", "Sgt.", "Cpl.",
        "vs.", "etc.", "i.e.", "e.g.", "approx.", "dept.",
    ]
    for abbr in abbreviations:
        protected = protected.replace(abbr, abbr.replace(".", "<!DOT!>"))

    # Split on sentence-ending punctuation followed by whitespace
    # But not inside quotes
    raw_sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z"\u201c])', protected)

    # Restore abbreviation dots
    sentences = []
    for s in raw_sentences:
        s = s.replace("<!DOT!>", ".").strip()
        if s:
            sentences.append(s)

    return sentences


def _is_inside_quote(text: str) -> bool:
    """Check if text has an unclosed quote (odd number of quote marks)."""
    double_count = text.count('"')
    return double_count % 2 != 0


def _extract_chapter_heading(text: str):
    """
    If the text starts with a chapter heading line, split it out.
    Returns (heading_text, remaining_text) or (None, original_text).
    """
    match = _CHAPTER_HEADING_RE.match(text.strip())
    if match:
        heading = match.group(1).strip()
        # Remove the heading from the text
        remaining = text.strip()[match.end():].strip()
        return heading, remaining
    return None, text


def chunk_text(
    text: str,
    chapter_id: int,
    max_chars: int = 400,
    start_chunk_id: int = 1,
) -> List[Chunk]:
    """
    Split text into TTS-ready chunks.

    Rules:
    - Chapter heading is always its own chunk (for longer pause after it)
    - Never split mid-sentence
    - Never split inside quoted dialogue
    - Target max_chars per chunk (soft limit: can exceed to keep sentence intact)
    - Each chunk gets a sequential chunk_id starting from start_chunk_id

    Args:
        text: Chapter text to chunk.
        chapter_id: ID of the chapter this text belongs to.
        max_chars: Target maximum characters per chunk.
        start_chunk_id: Starting chunk ID for numbering.

    Returns:
        List of Chunk objects.
    """
    chunks = []
    chunk_id = start_chunk_id

    # Extract chapter heading as its own chunk
    heading, body = _extract_chapter_heading(text)
    if heading:
        chunks.append(Chunk(
            chunk_id=chunk_id,
            chapter_id=chapter_id,
            text=heading,
            char_count=len(heading),
            is_chapter_heading=True,
        ))
        chunk_id += 1
        text = body

    sentences = _split_into_sentences(text)

    if not sentences:
        return chunks

    current_sentences = []
    current_length = 0

    for sentence in sentences:
        sentence_len = len(sentence)

        # Check if adding this sentence would exceed the limit
        would_exceed = (current_length + sentence_len + 1) > max_chars

        if would_exceed and current_sentences:
            # Check if we're mid-quote — if so, keep accumulating
            current_text = " ".join(current_sentences)
            if _is_inside_quote(current_text):
                # Don't split inside a quote, keep adding
                current_sentences.append(sentence)
                current_length += sentence_len + 1
                continue

            # Flush the current chunk
            chunk_text_str = " ".join(current_sentences)
            chunks.append(Chunk(
                chunk_id=chunk_id,
                chapter_id=chapter_id,
                text=chunk_text_str.strip(),
                char_count=len(chunk_text_str.strip()),
            ))
            chunk_id += 1

            # Start new chunk with current sentence
            current_sentences = [sentence]
            current_length = sentence_len
        else:
            # Accumulate
            current_sentences.append(sentence)
            current_length += sentence_len + 1

    # Flush remaining sentences
    if current_sentences:
        chunk_text_str = " ".join(current_sentences)
        chunks.append(Chunk(
            chunk_id=chunk_id,
            chapter_id=chapter_id,
            text=chunk_text_str.strip(),
            char_count=len(chunk_text_str.strip()),
        ))

    return chunks
