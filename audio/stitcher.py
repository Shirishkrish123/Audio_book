"""
Audio Stitcher
Concatenates per-chunk WAV files into per-chapter audio,
inserting configurable silence between chunks.
"""

import os
from typing import List
from pydub import AudioSegment


def create_silence(duration_ms: int, sample_rate: int = 24000) -> AudioSegment:
    """Create a silent AudioSegment of given duration."""
    return AudioSegment.silent(duration=duration_ms, frame_rate=sample_rate)


def stitch_chapter(
    wav_paths: List[str],
    output_path: str,
    silence_between_sec: float = 0.4,
    chapter_break_sec: float = 1.5,
    heading_flags: List[bool] = None,
    sample_rate: int = 24000,
) -> float:
    """
    Concatenate WAV chunks into a single chapter audio file.

    Args:
        wav_paths: Ordered list of WAV file paths for this chapter.
        output_path: Where to save the stitched output.
        silence_between_sec: Silence to insert between regular chunks (seconds).
        chapter_break_sec: Longer silence to insert after chapter heading (seconds).
        heading_flags: List of bools matching wav_paths — True if chunk is a heading.
        sample_rate: Audio sample rate.

    Returns:
        Total duration of the stitched audio in seconds.
    """
    if not wav_paths:
        raise ValueError("No WAV files provided for stitching.")

    if heading_flags is None:
        heading_flags = [False] * len(wav_paths)

    silence_ms = int(silence_between_sec * 1000)
    chapter_break_ms = int(chapter_break_sec * 1000)
    silence_normal = create_silence(silence_ms, sample_rate)
    silence_heading = create_silence(chapter_break_ms, sample_rate)

    # Build combined audio
    combined = AudioSegment.empty()

    for i, wav_path in enumerate(wav_paths):
        if not os.path.exists(wav_path):
            print(f"  WARNING: Missing chunk file, skipping: {wav_path}")
            continue

        try:
            chunk_audio = AudioSegment.from_wav(wav_path)
        except Exception as e:
            print(f"  WARNING: Corrupt chunk file, skipping: {wav_path} ({e})")
            continue
        combined += chunk_audio

        # Add silence between chunks (but not after the last one)
        if i < len(wav_paths) - 1:
            if heading_flags[i]:
                # Longer pause after chapter heading
                combined += silence_heading
            else:
                combined += silence_normal

    # Ensure output directory exists
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    # Export as WAV (intermediate format)
    combined.export(output_path, format="wav")

    duration_sec = len(combined) / 1000.0
    return duration_sec

