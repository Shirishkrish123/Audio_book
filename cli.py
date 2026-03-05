"""
Audiobook AI Agent — CLI Entry Point
Converts books (TXT/PDF/EPUB) into chapter-aware audiobooks using Kokoro TTS.

Usage:
    python cli.py input.epub
    python cli.py input.pdf --voice am_michael --speed 1.1
    python cli.py input.txt --chapters none --output ./my_audiobook/
    python cli.py input.epub --resume
    python cli.py input.epub --config my_config.yaml
"""

import argparse
import os
import sys
import yaml

# Use GPU for ONNX Runtime if available (set before any model loading)
os.environ.setdefault("ONNX_PROVIDER", "CUDAExecutionProvider")

# Ensure ffmpeg and cuDNN are on PATH
for _extra_path in [
    os.path.expanduser(r"~\AppData\Local\Microsoft\WinGet\Links"),
    os.path.expanduser(r"~\AppData\Local\Programs\Python\Python310\Lib\site-packages\nvidia\cudnn\bin"),
]:
    if os.path.isdir(_extra_path) and _extra_path not in os.environ.get("PATH", ""):
        os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + _extra_path

from agent.controller import AudiobookController


def load_config(config_path: str) -> dict:
    """Load configuration from a YAML file."""
    if not os.path.exists(config_path):
        print(f"Config file not found: {config_path}")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def main():
    parser = argparse.ArgumentParser(
        prog="audiobookify",
        description="Convert books into audiobooks using Kokoro TTS.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cli.py book.epub
  python cli.py book.pdf --voice am_michael --speed 1.1
  python cli.py book.txt --chapters none --output ./audiobooks/
  python cli.py book.epub --resume

Available voices (English):
  Female: af_heart (*), af_bella, af_sarah, af_nova, af_nicole
  Male:   am_michael, am_adam, am_eric, am_fenrir, am_puck
        """,
    )

    parser.add_argument(
        "input",
        help="Path to the input file (TXT, PDF, or EPUB)",
    )
    parser.add_argument(
        "--voice", "-v",
        default=None,
        help="Narrator voice (default: af_heart). See --help for full list.",
    )
    parser.add_argument(
        "--speed", "-s",
        type=float,
        default=None,
        help="Speech speed, e.g. 0.8 (slow), 1.0 (normal), 1.2 (fast). Default: 1.0",
    )
    parser.add_argument(
        "--chapters", "-c",
        choices=["auto", "regex", "fallback", "none"],
        default=None,
        help="Chapter detection mode (default: auto)",
    )
    parser.add_argument(
        "--output", "-o",
        default=None,
        help="Output directory (default: ./audiobooks)",
    )
    parser.add_argument(
        "--format", "-f",
        choices=["mp3", "wav", "m4b"],
        default=None,
        help="Output audio format (default: mp3)",
    )
    parser.add_argument(
        "--resume", "-r",
        action="store_true",
        help="Resume from last completed chunk (skip existing WAVs)",
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Path to YAML config file (default: config.yaml)",
    )
    parser.add_argument(
        "--max-chunk-chars",
        type=int,
        default=None,
        help="Max characters per TTS chunk (default: 400)",
    )

    args = parser.parse_args()

    # Validate input file
    if not os.path.exists(args.input):
        print(f"Error: Input file not found: {args.input}")
        sys.exit(1)

    # Load config
    config = {}
    if os.path.exists(args.config):
        config = load_config(args.config)

    # CLI args override config file
    if args.voice:
        config["voice"] = args.voice
    if args.speed is not None:
        config["speed"] = args.speed
    if args.chapters:
        config["chapter_mode"] = args.chapters
    if args.output:
        config["output_dir"] = args.output
    if args.format:
        config["output_format"] = args.format
    if args.max_chunk_chars:
        config["max_chunk_chars"] = args.max_chunk_chars

    # Run the pipeline
    controller = AudiobookController(config)
    summary = controller.run(args.input, resume=args.resume)

    # Print output file locations
    print("Output files:")
    for f in summary.get("output_files", []):
        print(f"  -> {f}")


if __name__ == "__main__":
    main()
