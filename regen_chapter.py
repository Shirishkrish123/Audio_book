"""
Regenerate a single chapter's audio.
Useful when one chapter is corrupted or was generated with old settings.

Usage:
    python regen_chapter.py book.epub --chapter 2
    python regen_chapter.py book.epub --chapter 2 --voice am_michael
"""

import os
import sys
import argparse
import shutil
import yaml

# GPU for ONNX Runtime
os.environ.setdefault("ONNX_PROVIDER", "CUDAExecutionProvider")

# Ensure ffmpeg and cuDNN are on PATH
for _extra_path in [
    os.path.expanduser(r"~\AppData\Local\Microsoft\WinGet\Links"),
    os.path.expanduser(r"~\AppData\Local\Programs\Python\Python310\Lib\site-packages\nvidia\cudnn\bin"),
]:
    if os.path.isdir(_extra_path) and _extra_path not in os.environ.get("PATH", ""):
        os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + _extra_path

from agent.loader import load_document
from agent.chapter_detector import detect_chapters
from agent.chunker import chunk_text
from tts.kokoro_runner import KokoroRunner
from audio.stitcher import stitch_chapter
from audio.normalizer import normalize_and_export


def main():
    parser = argparse.ArgumentParser(description="Regenerate a single chapter")
    parser.add_argument("input", help="Path to input file (EPUB/PDF/TXT)")
    parser.add_argument("--chapter", "-c", type=int, required=True,
                        help="Chapter ID to regenerate (from chapters.json)")
    parser.add_argument("--config", default="config.yaml", help="Config file")
    args = parser.parse_args()

    # Load config
    config = {}
    if os.path.exists(args.config):
        with open(args.config, "r") as f:
            config = yaml.safe_load(f) or {}

    voice = config.get("voice", "af_heart")
    speed = config.get("speed", 1.0)
    lang = config.get("lang", "en-us")
    max_chunk_chars = config.get("max_chunk_chars", 400)
    silence_sec = config.get("silence_between_chunks_sec", 0.4)
    output_format = config.get("output_format", "mp3")
    mp3_bitrate = config.get("mp3_bitrate", 192)
    chapter_mode = config.get("chapter_mode", "auto")
    fallback_chars = config.get("fallback_chapter_chars", 5000)
    output_dir = config.get("output_dir", "./audiobooks")

    book_name = os.path.splitext(os.path.basename(args.input))[0]
    book_dir = os.path.join(output_dir, book_name)

    # ── Step 1: Load & detect chapters ──
    print(f"\n[1/4] Loading {args.input}...")
    result = load_document(args.input)
    text = result.text

    chapters = detect_chapters(
        text, mode=chapter_mode,
        fallback_size=fallback_chars, toc=result.toc,
    )

    # Find the target chapter
    target = None
    for ch in chapters:
        if ch.chapter_id == args.chapter:
            target = ch
            break

    if target is None:
        print(f"\n  [X] Chapter {args.chapter} not found. Available chapters:")
        for ch in chapters:
            print(f"    Ch.{ch.chapter_id}: {ch.title}")
        sys.exit(1)

    print(f"      [OK] Found chapter {target.chapter_id}: {target.title}")
    print(f"      [OK] Text range: {target.start_index} -> {target.end_index} ({target.text_length:,} chars)")

    # ── Step 2: Chunk ──
    print(f"\n[2/4] Chunking chapter text...")
    chapter_text = text[target.start_index:target.end_index]
    chunks = chunk_text(
        chapter_text,
        chapter_id=target.chapter_id,
        max_chars=max_chunk_chars,
        start_chunk_id=1,
    )
    print(f"      [OK] {len(chunks)} chunks")

    # ── Step 3: Synthesize ──
    print(f"\n[3/4] Synthesizing ({voice}, {speed}x)...")
    temp_dir = os.path.join(book_dir, f"_regen_ch{target.chapter_id:03d}")
    os.makedirs(temp_dir, exist_ok=True)

    tts = KokoroRunner(
        model_path=config.get("model_path", "kokoro-v1.0.onnx"),
        voices_path=config.get("voices_path", "voices-v1.0.bin"),
    )

    wav_paths = []
    heading_flags = []
    for i, chunk in enumerate(chunks):
        wav_path = os.path.join(temp_dir, f"chunk_{i:04d}.wav")
        print(f"      [{i+1}/{len(chunks)}] {len(chunk.text)} chars...", end="", flush=True)
        tts.synthesize(
            text=chunk.text,
            output_path=wav_path,
            voice=voice, speed=speed, lang=lang,
        )
        wav_paths.append(wav_path)
        heading_flags.append(chunk.is_chapter_heading)
        print(" [OK]")

    # ── Step 4: Stitch & Export ──
    print(f"\n[4/4] Stitching & exporting...")
    chapter_wav = os.path.join(temp_dir, "chapter_stitched.wav")
    duration = stitch_chapter(
        wav_paths, chapter_wav,
        silence_between_sec=silence_sec,
        heading_flags=heading_flags,
    )

    # Build output filename (same format as controller)
    safe_title = "".join(c if c.isalnum() or c in " _-" else "_" for c in target.title)
    safe_title = safe_title.strip()[:50]
    final_path = os.path.join(book_dir, f"chapter_{target.chapter_id:03d}_{safe_title}.{output_format}")

    normalize_and_export(
        input_wav=chapter_wav,
        output_path=final_path,
        output_format=output_format,
        bitrate=mp3_bitrate,
        metadata={
            "title": target.title,
            "track": str(target.chapter_id),
            "album": book_name,
        },
    )

    # Cleanup temp files
    shutil.rmtree(temp_dir)

    print(f"\n{'=' * 50}")
    print(f"  [OK] Chapter {target.chapter_id}: {target.title}")
    print(f"  [OK] Duration: {duration:.1f}s ({duration/60:.1f} min)")
    print(f"  [OK] Output: {final_path}")
    print(f"{'=' * 50}\n")


if __name__ == "__main__":
    main()
