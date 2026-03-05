"""
Text Cleaner & Normalizer
Prepares raw extracted text for TTS by removing artifacts
and normalizing punctuation, whitespace, and chapter headings.
"""

import re

# Map digits to spoken words for chapter headings
_DIGIT_WORDS = {
    "0": "Zero", "1": "One", "2": "Two", "3": "Three", "4": "Four",
    "5": "Five", "6": "Six", "7": "Seven", "8": "Eight", "9": "Nine",
    "10": "Ten", "11": "Eleven", "12": "Twelve", "13": "Thirteen",
    "14": "Fourteen", "15": "Fifteen", "16": "Sixteen", "17": "Seventeen",
    "18": "Eighteen", "19": "Nineteen", "20": "Twenty",
    "21": "Twenty-One", "22": "Twenty-Two", "23": "Twenty-Three",
    "24": "Twenty-Four", "25": "Twenty-Five", "26": "Twenty-Six",
    "27": "Twenty-Seven", "28": "Twenty-Eight", "29": "Twenty-Nine",
    "30": "Thirty", "31": "Thirty-One", "32": "Thirty-Two",
    "33": "Thirty-Three", "34": "Thirty-Four", "35": "Thirty-Five",
    "36": "Thirty-Six", "37": "Thirty-Seven", "38": "Thirty-Eight",
    "39": "Thirty-Nine", "40": "Forty", "50": "Fifty",
    "60": "Sixty", "70": "Seventy", "80": "Eighty", "90": "Ninety",
    "100": "One Hundred",
}

# Roman numeral mapping
_ROMAN_MAP = {
    "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5,
    "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10,
    "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15,
    "XVI": 16, "XVII": 17, "XVIII": 18, "XIX": 19, "XX": 20,
    "XXI": 21, "XXII": 22, "XXIII": 23, "XXIV": 24, "XXV": 25,
    "XXX": 30, "XL": 40, "L": 50,
}


def _number_to_word(n: str) -> str:
    """Convert a number string to its spoken word form."""
    if n in _DIGIT_WORDS:
        return _DIGIT_WORDS[n]
    return n  # Fallback: keep the number as-is


def _roman_to_word(roman: str) -> str:
    """Convert a Roman numeral string to its spoken word form."""
    roman_upper = roman.upper()
    if roman_upper in _ROMAN_MAP:
        num = str(_ROMAN_MAP[roman_upper])
        return _number_to_word(num)
    return roman  # Fallback: keep original


def remove_page_numbers(text: str) -> str:
    """Remove standalone page numbers (lines that are just a number)."""
    return re.sub(r"^\s*\d{1,4}\s*$", "", text, flags=re.MULTILINE)


def remove_headers_footers(text: str) -> str:
    """Remove common header/footer patterns (repeated short lines)."""
    lines = text.split("\n")
    cleaned = []
    for line in lines:
        stripped = line.strip()
        # Skip very short lines that look like headers/footers (all caps, < 5 words)
        if stripped and len(stripped.split()) <= 3 and stripped.isupper() and len(stripped) < 50:
            # Could be a header/footer — but also could be a chapter title
            # Only remove if it doesn't look like "CHAPTER"
            if not re.match(r"^CHAPTER\b", stripped, re.IGNORECASE):
                continue
        cleaned.append(line)
    return "\n".join(cleaned)


def fix_line_breaks(text: str) -> str:
    """Fix broken line wraps (mid-word line breaks from PDFs)."""
    # Fix hyphenated line breaks: "rea-\nson" → "reason"
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)
    # Merge lines that don't end with sentence-ending punctuation
    # (a line ending mid-sentence was likely a PDF line wrap)
    text = re.sub(r"([a-z,;])\s*\n\s*([a-z])", r"\1 \2", text)
    return text


def normalize_whitespace(text: str) -> str:
    """Collapse multiple whitespace into single spaces, trim lines."""
    # Collapse multiple blank lines into one
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Collapse multiple spaces
    text = re.sub(r"[ \t]{2,}", " ", text)
    # Trim each line
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(lines)


def normalize_quotes(text: str) -> str:
    """Normalize smart/fancy quotes to standard ASCII quotes."""
    # Smart double quotes
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    # Smart single quotes / apostrophes
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    # Other dashes
    text = text.replace("\u2014", " — ")  # em dash
    text = text.replace("\u2013", " – ")  # en dash
    # Ellipsis
    text = text.replace("\u2026", "...")
    return text


def convert_bullets(text: str) -> str:
    """Convert bullet point characters to spoken equivalents."""
    # Replace bullet characters with a pause-friendly format
    text = re.sub(r"^\s*[•●○▪▸►]\s*", "  ", text, flags=re.MULTILINE)
    # Numbered lists: "1." "2." etc. → keep as-is (TTS handles these)
    return text


def normalize_chapter_headings(text: str) -> str:
    """Convert chapter headings to spoken form.
    'Chapter 3' → 'Chapter Three'
    'CHAPTER IV' → 'Chapter Four'
    """
    # "Chapter <number>"
    def _replace_chapter_num(match):
        prefix = match.group(1)
        num = match.group(2)
        word = _number_to_word(num)
        return f"Chapter {word}"

    text = re.sub(
        r"(chapter)\s+(\d{1,3})",
        _replace_chapter_num,
        text,
        flags=re.IGNORECASE,
    )

    # "Chapter <Roman numeral>" — only common ones
    def _replace_chapter_roman(match):
        roman = match.group(2)
        word = _roman_to_word(roman)
        return f"Chapter {word}"

    text = re.sub(
        r"(chapter)\s+([IVXLC]{1,6})(?=\s|$|[:.\-])",
        _replace_chapter_roman,
        text,
        flags=re.IGNORECASE,
    )

    return text


def clean_text(raw_text: str) -> str:
    """
    Full cleaning pipeline. Apply all normalization steps in order.
    Returns TTS-ready text.
    """
    text = raw_text

    # Step 1: Remove artifacts
    text = remove_page_numbers(text)
    text = remove_headers_footers(text)

    # Step 2: Fix structural issues
    text = fix_line_breaks(text)
    text = normalize_whitespace(text)

    # Step 3: Normalize characters
    text = normalize_quotes(text)
    text = convert_bullets(text)

    # Step 4: Humanize headings
    text = normalize_chapter_headings(text)

    return text.strip()
