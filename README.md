# Audiobook Generator 🎧

Convert EPUB, PDF, and TXT books into chapter-organized MP3 audiobooks using local neural TTS — no cloud API, no cost per word.

## Features

- **Multi-format input** — EPUB, PDF, and plain text
- **Intelligent chapter detection** — uses document TOC metadata, regex patterns, or length-based fallback
- **Sentence-aware chunking** — never splits mid-sentence or inside dialogue
- **Neural TTS** — Kokoro ONNX model with multiple voices and 8 language support
- **GPU accelerated** — CUDA/cuDNN for 10-20x faster synthesis
- **Resume capability** — restart interrupted runs without redoing completed work
- **Audio normalization** — EBU R128 loudness standard via FFmpeg
- **Web player** — dark-themed browser UI with chapter navigation and progress persistence
- **Single chapter regeneration** — fix one chapter without reprocessing the whole book

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

You also need [FFmpeg](https://ffmpeg.org/download.html) installed and on your PATH.

### 2. Download the TTS model

Download these two files into the project root:
- [`kokoro-v1.0.onnx`](https://github.com/thewh1teagle/kokoro-onnx/releases) (325 MB)
- [`voices-v1.0.bin`](https://github.com/thewh1teagle/kokoro-onnx/releases) (28 MB)

### 3. Generate an audiobook

```bash
python cli.py "MyBook.epub"
```

Output goes to `audiobooks/MyBook/` as numbered MP3 files.

### 4. Play it

```bash
python server.py
```

Open http://127.0.0.1:5000 in your browser.

## Usage

### CLI Options

```bash
python cli.py <input_file> [options]

Options:
  --voice TEXT      TTS voice name (default: af_heart)
  --speed FLOAT     Playback speed 0.5-2.0 (default: 0.85)
  --format TEXT     Output format: mp3, wav, m4b (default: mp3)
  --resume          Skip already-generated files
  --config PATH     Config file (default: config.yaml)
```

### Regenerate a single chapter

```bash
python regen_chapter.py "MyBook.epub" --chapter 3
```

### Configuration

Edit `config.yaml` to change defaults:

```yaml
voice: af_heart
speed: 0.85
max_chunk_chars: 400
output_format: mp3
mp3_bitrate: 192
chapter_mode: auto     # auto, regex, fallback, none
```

## Architecture

```
EPUB/PDF/TXT → Loader → Cleaner → Chapter Detector → Chunker → TTS → Stitcher → Normalizer → MP3
```

| Stage | Module | What it does |
|-------|--------|-------------|
| Load | `agent/loader.py` | Extracts text + TOC from EPUB/PDF/TXT |
| Clean | `agent/cleaner.py` | Removes artifacts, normalizes text for TTS |
| Detect | `agent/chapter_detector.py` | Finds chapter boundaries (TOC → regex → fallback) |
| Chunk | `agent/chunker.py` | Splits into ~400 char sentence-safe chunks |
| Synthesize | `tts/kokoro_runner.py` | Neural TTS via Kokoro ONNX model |
| Stitch | `audio/stitcher.py` | Concatenates chunks with silence gaps |
| Export | `audio/normalizer.py` | EBU R128 loudness normalization + MP3 encoding |

## GPU Setup (Optional but recommended)

For NVIDIA GPU acceleration:

```bash
pip install onnxruntime-gpu nvidia-cudnn-cu12
```

The CLI automatically sets `ONNX_PROVIDER=CUDAExecutionProvider`. Falls back to CPU if GPU is unavailable.

## Running Tests

```bash
pytest tests/ -v
```

## Project Structure

```
├── cli.py                    # CLI entry point
├── config.yaml               # Default configuration
├── server.py                 # Web player server
├── regen_chapter.py          # Single chapter regeneration
├── agent/                    # Text processing pipeline
│   ├── loader.py
│   ├── cleaner.py
│   ├── chapter_detector.py
│   ├── chunker.py
│   └── controller.py         # Pipeline orchestrator
├── tts/
│   └── kokoro_runner.py       # TTS engine wrapper
├── audio/
│   ├── stitcher.py            # WAV concatenation
│   └── normalizer.py          # Loudness normalization + export
├── web/                       # Player frontend
│   ├── index.html
│   ├── style.css
│   └── player.js
└── tests/
    ├── test_cleaner.py
    ├── test_chunker.py
    ├── test_chapter_detector.py
    └── test_loader.py
```

## License

MIT
