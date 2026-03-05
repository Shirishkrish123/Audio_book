"""
Audio Normalizer & Exporter
Handles loudness normalization and format conversion via FFmpeg.
"""

import os
import subprocess
import json


def normalize_and_export(
    input_wav: str,
    output_path: str,
    output_format: str = "mp3",
    bitrate: int = 192,
    metadata: dict = None,
) -> str:
    """
    Normalize loudness and export to MP3 (or other format).

    Args:
        input_wav: Path to the input WAV file.
        output_path: Path for the output file (without extension).
        output_format: Output format ('mp3', 'wav', 'm4b').
        bitrate: Bitrate for MP3 encoding (kbps).
        metadata: Optional dict with title, artist, album, track.

    Returns:
        Path to the exported file.
    """
    if not os.path.exists(input_wav):
        raise FileNotFoundError(f"Input WAV not found: {input_wav}")

    # Ensure correct extension
    if not output_path.endswith(f".{output_format}"):
        output_path = f"{output_path}.{output_format}"

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    # Build FFmpeg command
    cmd = [
        "ffmpeg", "-y",  # Overwrite output
        "-i", input_wav,
        "-filter:a", "loudnorm",  # EBU R128 loudness normalization
    ]

    # Add metadata if provided
    if metadata:
        if "title" in metadata:
            cmd.extend(["-metadata", f"title={metadata['title']}"])
        if "artist" in metadata:
            cmd.extend(["-metadata", f"artist={metadata['artist']}"])
        if "album" in metadata:
            cmd.extend(["-metadata", f"album={metadata['album']}"])
        if "track" in metadata:
            cmd.extend(["-metadata", f"track={metadata['track']}"])

    # Format-specific options
    if output_format == "mp3":
        cmd.extend(["-codec:a", "libmp3lame", "-b:a", f"{bitrate}k"])
    elif output_format == "m4b":
        cmd.extend(["-codec:a", "aac", "-b:a", f"{bitrate}k"])
    # WAV: no extra encoding needed

    cmd.append(output_path)

    # Run FFmpeg
    result = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    if result.returncode != 0:
        # Retry without loudnorm filter (some edge-case WAVs cause it to fail)
        print(f"  [!] FFmpeg loudnorm failed, retrying without normalization...")
        cmd_fallback = [c for c in cmd if c != "loudnorm"]
        result2 = subprocess.run(
            cmd_fallback,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result2.returncode != 0:
            raise RuntimeError(
                f"FFmpeg failed (exit {result2.returncode}):\n{result2.stderr}"
            )

    return output_path


def get_audio_duration(file_path: str) -> float:
    """Get duration of an audio file in seconds using ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        file_path,
    ]

    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    if result.returncode != 0:
        return 0.0

    try:
        data = json.loads(result.stdout)
        return float(data["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError):
        return 0.0
