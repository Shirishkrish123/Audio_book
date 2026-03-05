"""
Pipeline Controller
Orchestrates the full audiobook generation pipeline:
  Load → Clean → Detect Chapters → Chunk → Synthesize → Stitch → Export
Supports resume capability by skipping already-generated chunks.
"""

import os
import json
import time
from typing import List

from agent.loader import load_document
from agent.chapter_detector import detect_chapters, Chapter, save_chapters_metadata
from agent.chunker import chunk_text, Chunk
from tts.kokoro_runner import KokoroRunner
from audio.stitcher import stitch_chapter
from audio.normalizer import normalize_and_export, get_audio_duration
from tqdm import tqdm


class AudiobookController:
    """
    Main controller that runs the full audiobook generation pipeline.
    """

    def __init__(self, config: dict):
        """
        Args:
            config: Dict of configuration values (from config.yaml).
        """
        self.config = config
        self.output_dir = config.get("output_dir", "./audiobooks")
        self.logs_dir = config.get("logs_dir", "./logs")
        self.voice = config.get("voice", "af_heart")
        self.speed = config.get("speed", 1.0)
        self.lang = config.get("lang", "en-us")
        self.max_chunk_chars = config.get("max_chunk_chars", 400)
        self.silence_sec = config.get("silence_between_chunks_sec", 0.4)
        self.output_format = config.get("output_format", "mp3")
        self.mp3_bitrate = config.get("mp3_bitrate", 192)
        self.chapter_mode = config.get("chapter_mode", "auto")
        self.fallback_chapter_chars = config.get("fallback_chapter_chars", 5000)

        # TTS engine (lazy init)
        self._tts = None

    def _get_tts(self) -> KokoroRunner:
        """Lazy-initialize TTS engine."""
        if self._tts is None:
            log_path = os.path.join(self.logs_dir, "chunks.jsonl")
            self._tts = KokoroRunner(
                model_path=self.config.get("model_path", "kokoro-v1.0.onnx"),
                voices_path=self.config.get("voices_path", "voices-v1.0.bin"),
                log_path=log_path,
            )
        return self._tts

    def _chunk_wav_path(self, chapter_id: int, chunk_id: int) -> str:
        """Get the WAV path for a specific chunk."""
        chunks_dir = os.path.join(self._book_output_dir, "chunks")
        return os.path.join(chunks_dir, f"ch{chapter_id:03d}_chunk{chunk_id:04d}.wav")

    def _chapter_wav_path(self, chapter_id: int) -> str:
        """Get the stitched WAV path for a chapter."""
        return os.path.join(self._book_output_dir, "chapters_wav", f"chapter_{chapter_id:03d}.wav")

    def _chapter_output_path(self, chapter_id: int, title: str) -> str:
        """Get the final output path for a chapter."""
        # Sanitize title for filename
        safe_title = "".join(c if c.isalnum() or c in " _-" else "_" for c in title)
        safe_title = safe_title.strip()[:50]
        return os.path.join(
            self._book_output_dir,
            f"chapter_{chapter_id:03d}_{safe_title}.{self.output_format}"
        )

    def run(self, input_path: str, resume: bool = False) -> dict:
        """
        Run the full audiobook generation pipeline.

        Args:
            input_path: Path to the input document (TXT/PDF/EPUB).
            resume: If True, skip chunks whose WAV files already exist.

        Returns:
            Summary dict with total chapters, chunks, duration, etc.
        """
        start_time = time.time()

        # Create book-specific output folder from input filename
        book_name = os.path.splitext(os.path.basename(input_path))[0]
        self._book_output_dir = os.path.join(self.output_dir, book_name)

        # Ensure base directories exist
        os.makedirs(self._book_output_dir, exist_ok=True)
        os.makedirs(self.logs_dir, exist_ok=True)

        # ── Step 1: Load & Clean ──────────────────────────────────
        print("\n" + "=" * 60)
        print("  AUDIOBOOK GENERATOR")
        print("=" * 60)
        print(f"\n  Input:  {input_path}")
        print(f"  Voice:  {self.voice}")
        print(f"  Speed:  {self.speed}")
        print(f"  Output: {self._book_output_dir}")

        print(f"\n[1/5] Loading document...")
        result = load_document(input_path)
        text = result.text
        print(f"      [OK] Loaded {len(text):,} characters")
        if result.toc:
            print(f"      [OK] Found {len(result.toc)} TOC entries ({result.source_format.upper()})")

        # ── Step 2: Detect Chapters ───────────────────────────────
        print(f"\n[2/5] Detecting chapters (mode: {self.chapter_mode})...")
        chapters = detect_chapters(
            text,
            mode=self.chapter_mode,
            fallback_size=self.fallback_chapter_chars,
            toc=result.toc,
        )
        print(f"      [OK] Found {len(chapters)} chapter(s)")
        for ch in chapters:
            print(f"        Ch.{ch.chapter_id}: {ch.title} ({ch.text_length:,} chars)")

        # Save chapter metadata
        chapters_meta_path = os.path.join(self.logs_dir, "chapters.json")
        save_chapters_metadata(chapters, chapters_meta_path)

        # ── Resume check: skip entirely if all chapter MP3s exist ─
        if resume:
            existing_mp3s = []
            for ch in chapters:
                final_path = self._chapter_output_path(ch.chapter_id, ch.title)
                if os.path.exists(final_path):
                    existing_mp3s.append(final_path)

            chunks_dir = os.path.join(self._book_output_dir, "chunks")
            chapters_wav_dir = os.path.join(self._book_output_dir, "chapters_wav")
            no_intermediates = (
                not os.path.exists(chunks_dir) or len(os.listdir(chunks_dir)) == 0
            ) and (
                not os.path.exists(chapters_wav_dir) or len(os.listdir(chapters_wav_dir)) == 0
            )

            if len(existing_mp3s) == len(chapters) and no_intermediates:
                print(f"\n      [OK] All {len(chapters)} chapter MP3s already exist. Nothing to do!")
                print(f"      Output: {self._book_output_dir}")
                return {
                    "input_file": input_path,
                    "total_chapters": len(chapters),
                    "status": "already_complete",
                    "output_files": existing_mp3s,
                }
            elif existing_mp3s:
                print(f"\n      [~] {len(existing_mp3s)}/{len(chapters)} chapters already exported")

        # ── Step 3: Chunk All Chapters ────────────────────────────
        print(f"\n[3/5] Chunking text (max {self.max_chunk_chars} chars/chunk)...")
        all_chunks: List[Chunk] = []
        chunk_id_counter = 1

        for chapter in chapters:
            chapter_text = text[chapter.start_index:chapter.end_index]
            chapter_chunks = chunk_text(
                chapter_text,
                chapter_id=chapter.chapter_id,
                max_chars=self.max_chunk_chars,
                start_chunk_id=chunk_id_counter,
            )
            all_chunks.extend(chapter_chunks)
            chunk_id_counter += len(chapter_chunks)
            print(f"        Ch.{chapter.chapter_id}: {len(chapter_chunks)} chunks")

        print(f"      [OK] Total chunks: {len(all_chunks)}")

        # Ensure intermediate directories exist for synthesis
        os.makedirs(os.path.join(self._book_output_dir, "chunks"), exist_ok=True)
        os.makedirs(os.path.join(self._book_output_dir, "chapters_wav"), exist_ok=True)

        # ── Step 4: Synthesize ────────────────────────────────────
        print(f"\n[4/5] Synthesizing audio...")
        tts = self._get_tts()

        skipped = 0
        synthesized = 0

        for chunk in tqdm(all_chunks, desc="  Synthesizing", unit="chunk"):
            wav_path = self._chunk_wav_path(chunk.chapter_id, chunk.chunk_id)

            # Resume: skip if WAV already exists
            if resume and os.path.exists(wav_path):
                skipped += 1
                continue

            tts.synthesize(
                text=chunk.text,
                output_path=wav_path,
                voice=self.voice,
                speed=self.speed,
                lang=self.lang,
                chunk_id=chunk.chunk_id,
                chapter_id=chunk.chapter_id,
            )
            synthesized += 1

        print(f"      [OK] Synthesized: {synthesized}, Skipped: {skipped}")

        # ── Step 5: Stitch & Export ───────────────────────────────
        print(f"\n[5/5] Stitching chapters & exporting {self.output_format.upper()}...")
        total_duration = 0.0
        output_files = []
        chapters_skipped = 0

        for chapter in chapters:
            final_path = self._chapter_output_path(chapter.chapter_id, chapter.title)

            # Resume: skip chapters whose MP3 already exists
            if resume and os.path.exists(final_path):
                duration = get_audio_duration(final_path)
                total_duration += duration
                output_files.append(final_path)
                chapters_skipped += 1
                print(f"      [OK] Ch.{chapter.chapter_id}: already exists ({duration:.1f}s)")
                continue

            # Gather chunk WAVs for this chapter
            chapter_chunks = [c for c in all_chunks if c.chapter_id == chapter.chapter_id]
            wav_paths = [
                self._chunk_wav_path(chapter.chapter_id, c.chunk_id)
                for c in chapter_chunks
            ]

            # Build heading flags for the stitcher
            heading_flags = [c.is_chapter_heading for c in chapter_chunks]

            # Stitch
            chapter_wav = self._chapter_wav_path(chapter.chapter_id)
            chapter_duration = stitch_chapter(
                wav_paths, chapter_wav,
                silence_between_sec=self.silence_sec,
                heading_flags=heading_flags,
            )

            # Normalize & export
            normalize_and_export(
                input_wav=chapter_wav,
                output_path=final_path,
                output_format=self.output_format,
                bitrate=self.mp3_bitrate,
                metadata={
                    "title": chapter.title,
                    "track": str(chapter.chapter_id),
                    "album": os.path.basename(input_path),
                },
            )

            total_duration += chapter_duration
            output_files.append(final_path)
            print(f"      [OK] Ch.{chapter.chapter_id}: {chapter_duration:.1f}s -> {final_path}")

        if chapters_skipped:
            print(f"      [~] Skipped {chapters_skipped} already-exported chapter(s)")

        # ── Cleanup intermediate files ─────────────────────────────
        import shutil
        chunks_dir = os.path.join(self._book_output_dir, "chunks")
        chapters_wav_dir = os.path.join(self._book_output_dir, "chapters_wav")

        cleaned_size = 0
        for d in [chunks_dir, chapters_wav_dir]:
            if os.path.exists(d):
                for f in os.listdir(d):
                    cleaned_size += os.path.getsize(os.path.join(d, f))
                shutil.rmtree(d)

        cleaned_mb = cleaned_size / (1024 * 1024)
        print(f"\n      [OK] Cleaned up intermediate files ({cleaned_mb:.1f} MB freed)")

        # ── Summary ───────────────────────────────────────────────
        elapsed = time.time() - start_time
        summary = {
            "input_file": input_path,
            "total_chapters": len(chapters),
            "total_chunks": len(all_chunks),
            "total_duration_sec": round(total_duration, 2),
            "total_duration_min": round(total_duration / 60, 2),
            "processing_time_sec": round(elapsed, 2),
            "output_format": self.output_format,
            "output_files": output_files,
            "voice": self.voice,
            "speed": self.speed,
        }

        # Save summary
        summary_path = os.path.join(self.logs_dir, "summary.json")
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)

        print(f"\n{'=' * 60}")
        print(f"  DONE!")
        print(f"  Chapters:   {len(chapters)}")
        print(f"  Duration:   {total_duration / 60:.1f} minutes")
        print(f"  Time taken: {elapsed:.1f} seconds")
        print(f"  Output:     {self.output_dir}")
        print(f"{'=' * 60}\n")

        return summary
