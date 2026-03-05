"""
Test script: verify chapter detection works with the EPUB's TOC metadata.
Run from the Audio_book directory: python test_chapters.py
"""
import glob
import os
import sys

from agent.loader import load_document
from agent.chapter_detector import detect_chapters, save_chapters_metadata


def main():
    # Find EPUB
    epub_files = glob.glob("*.epub")
    if not epub_files:
        print("No EPUB files found in current directory!")
        sys.exit(1)

    path = epub_files[0]
    print(f"=== Testing chapter detection: {os.path.basename(path)} ===\n")

    # Load
    result = load_document(path)
    print(f"Loaded {len(result.text):,} characters ({result.source_format.upper()})")
    print(f"TOC entries found: {len(result.toc)}")

    if result.toc:
        print("\n--- Raw TOC entries ---")
        for entry in result.toc:
            preview = result.text[entry.text_start:entry.text_start + 60].replace("\n", " ")
            print(f"  offset={entry.text_start:>6}  '{entry.title}'")
            print(f"           text: \"{preview}...\"")

    # Detect chapters
    print("\n--- Chapter Detection (mode=auto) ---")
    chapters = detect_chapters(
        result.text,
        mode="auto",
        toc=result.toc,
    )

    print(f"\nFound {len(chapters)} chapter(s):\n")
    for ch in chapters:
        preview = result.text[ch.start_index:ch.start_index + 80].replace("\n", " ")
        print(f"  Ch.{ch.chapter_id:>2}: {ch.title:<25} "
              f"({ch.text_length:>6,} chars)  "
              f"[{ch.start_index}-{ch.end_index}]")
        print(f"          \"{preview}...\"")

    # Save
    os.makedirs("logs", exist_ok=True)
    save_chapters_metadata(chapters, "logs/chapters_test.json")
    print(f"\nSaved to logs/chapters_test.json")


if __name__ == "__main__":
    main()
