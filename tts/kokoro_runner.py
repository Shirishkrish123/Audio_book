"""
Kokoro TTS Runner
Wraps the kokoro-onnx library for TTS synthesis.
Provides a clean interface for the pipeline controller.
"""

import os
import json
import time
import soundfile as sf
from kokoro_onnx import Kokoro


class KokoroRunner:
    """
    Wrapper around Kokoro TTS engine.
    Initializes once and provides a synthesize() method for each chunk.
    """

    def __init__(self, model_path: str, voices_path: str, log_path: str = None):
        """
        Args:
            model_path: Path to kokoro-v1.0.onnx
            voices_path: Path to voices-v1.0.bin
            log_path: Path to JSONL log file for chunk metadata
        """
        print(f"  Loading Kokoro model: {model_path}")
        self.kokoro = Kokoro(model_path, voices_path)
        self.log_path = log_path
        print("  [OK] Kokoro model loaded.")

    def synthesize(
        self,
        text: str,
        output_path: str,
        voice: str = "af_heart",
        speed: float = 1.0,
        lang: str = "en-us",
        chunk_id: int = None,
        chapter_id: int = None,
    ) -> dict:
        """
        Synthesize text to a WAV file.

        Args:
            text: Text to speak.
            output_path: Where to save the WAV file.
            voice: Voice name (e.g., 'af_heart', 'am_michael').
            speed: Playback speed (0.5 - 2.0).
            lang: Language code (e.g., 'en-us', 'en-gb').
            chunk_id: Optional chunk ID for logging.
            chapter_id: Optional chapter ID for logging.

        Returns:
            Dict with synthesis metadata (duration, sample_rate, etc.)
        """
        start_time = time.time()

        # Generate audio samples
        try:
            samples, sample_rate = self.kokoro.create(
                text, voice=voice, speed=speed, lang=lang
            )
        except Exception as e:
            # Generate silence fallback instead of crashing the pipeline
            import numpy as np
            print(f"\n  [!] TTS failed for chunk {chunk_id}: {e}")
            print(f"    Generating 0.5s silence as placeholder.")
            sample_rate = 24000
            samples = np.zeros(int(sample_rate * 0.5), dtype=np.float32)

        # Ensure output directory exists
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # Check for suspiciously short/silent output
        duration_sec = len(samples) / sample_rate
        if duration_sec < 0.1 and len(text.strip()) > 10:
            print(f"\n  [!] Chunk {chunk_id} produced very short audio ({duration_sec:.2f}s) "
                  f"for {len(text)} chars of text - may be silent")

        # Write WAV file
        sf.write(output_path, samples, sample_rate)

        elapsed = time.time() - start_time

        # Build metadata
        metadata = {
            "chunk_id": chunk_id,
            "chapter_id": chapter_id,
            "char_count": len(text),
            "duration_sec": round(duration_sec, 2),
            "voice": voice,
            "speed": speed,
            "sample_rate": sample_rate,
            "inference_time_sec": round(elapsed, 2),
            "output_file": output_path,
        }

        # Log to JSONL file
        if self.log_path:
            os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(metadata) + "\n")

        return metadata
