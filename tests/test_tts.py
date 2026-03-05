"""
Phase 1: Kokoro TTS Voice Exploration
Test all available English voices at your preferred speed.
"""

import os
import soundfile as sf
from kokoro_onnx import Kokoro

# Paths
MODEL_PATH = "kokoro-v1.0.onnx"
VOICES_PATH = "voices-v1.0.bin"
OUTPUT_DIR = "test_output"

# Test configuration
TEST_TEXT = (
 "Good morning! Today is a beautiful sunny day, and I'm excited to share "
    "some wonderful news with you. The garden is blooming with colorful flowers, "
    "the birds are singing, and there's fresh coffee on the table."
)

SPEED = 0.85

# ── All available English voices ──────────────────────────────
# Grade = official quality rating from Kokoro team

VOICES = {

    "af_heart":   "US Female * Grade A  (best overall)",
    
}


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("=" * 65)
    print("  KOKORO TTS - VOICE EXPLORATION")
    print(f"  Speed: {SPEED}  |  {len(VOICES)} voices")
    print("=" * 65)

    print(f"\n  Loading model...")
    kokoro = Kokoro(MODEL_PATH, VOICES_PATH)
    print("  [OK] Model loaded!\n")

    print(f"{'#':<4} {'Voice':<16} {'Info':<40} {'Duration':<10} {'Status'}")
    print("-" * 90)

    for i, (voice, info) in enumerate(VOICES.items(), 1):
        filename = f"{voice}_speed{SPEED}.wav"
        filepath = os.path.join(OUTPUT_DIR, filename)

        # For British voices, use en-gb lang code
        lang = "en-gb" if voice.startswith("b") else "en-us"

        try:
            samples, sample_rate = kokoro.create(
                TEST_TEXT, voice=voice, speed=SPEED, lang=lang
            )
            sf.write(filepath, samples, sample_rate)

            duration = len(samples) / sample_rate
            print(f"{i:<4} {voice:<16} {info:<40} {duration:.1f}s      [OK]")

        except Exception as e:
            print(f"{i:<4} {voice:<16} {info:<40} {'-':<10} [X] {e}")

    print(f"\n{'=' * 65}")
    print(f"  Done! Listen to files in '{OUTPUT_DIR}/' and pick your favorite.")
    print(f"  Then update config.yaml with your chosen voice + speed.")
    print(f"{'=' * 65}")


if __name__ == "__main__":
    main()
