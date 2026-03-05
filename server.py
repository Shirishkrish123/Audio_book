"""
Audiobook Player — Web Server
Serves MP3 files and provides API endpoints for the player UI.
Supports file uploads to generate new audiobooks.

Usage:
    python server.py
    python server.py --port 8080
"""

import os
import sys
import json
import uuid
import argparse
import subprocess
import threading
from flask import Flask, send_from_directory, jsonify, request, send_file

# Ensure ffmpeg/ffprobe are on PATH (WinGet install location)
_WINGET_LINKS = os.path.expanduser(r"~\AppData\Local\Microsoft\WinGet\Links")
if os.path.isdir(_WINGET_LINKS) and _WINGET_LINKS not in os.environ.get("PATH", ""):
    os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + _WINGET_LINKS

app = Flask(__name__, static_folder="web", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200 MB upload limit

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIOBOOKS_DIR = os.path.join(BASE_DIR, "audiobooks")
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOADS_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {".epub", ".pdf", ".txt"}

# ─── Job Tracking ──────────────────────────────────────────────
# In-memory store for background generation jobs
jobs = {}  # job_id -> {status, progress, book_name, log, ...}


def _run_generation(job_id: str, file_path: str):
    """Run cli.py in a subprocess and track progress."""
    job = jobs[job_id]
    job["status"] = "running"
    job["log"] = []

    try:
        # Force Python to flush stdout immediately (no buffering in pipe mode)
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"

        proc = subprocess.Popen(
            [sys.executable, "cli.py", file_path, "--resume"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=BASE_DIR,
            bufsize=1,  # line-buffered
            env=env,
        )

        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue

            job["log"].append(line)
            # Keep last 50 lines to avoid memory bloat
            if len(job["log"]) > 50:
                job["log"] = job["log"][-50:]

            # Parse progress from CLI output
            # Step lines: "[1/5] Loading document..." etc.
            if line.strip().startswith("[") and "/" in line and "]" in line:
                job["progress_line"] = line.strip()
            # Completion lines: "[OK] Ch.1: 45.2s -> ..."
            elif "[OK]" in line:
                job["progress_line"] = line.strip()
            # tqdm progress bar: "  Synthesizing:  50%|..."
            elif "%" in line and ("Synthesizing" in line or "chunk" in line.lower()):
                job["progress_line"] = line.strip()
            elif "Nothing to do" in line:
                job["progress_line"] = "Already complete!"

        proc.wait()

        if proc.returncode == 0:
            job["status"] = "done"
            job["progress_line"] = "[OK] Complete!"
        else:
            job["status"] = "error"
            job["progress_line"] = f"Process exited with code {proc.returncode}"

    except Exception as e:
        job["status"] = "error"
        job["progress_line"] = str(e)
        job["log"].append(f"ERROR: {e}")


def get_audio_duration(file_path: str) -> float:
    """Get duration of an audio file in seconds using ffprobe."""
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "quiet",
                "-print_format", "json",
                "-show_format",
                file_path,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            return float(data["format"]["duration"])
    except Exception:
        pass
    return 0.0


def parse_chapter_filename(filename: str) -> dict:
    """Parse chapter info from filename like 'chapter_001_Foreword.mp3'."""
    name = os.path.splitext(filename)[0]
    parts = name.split("_", 2)
    chapter_num = int(parts[1]) if len(parts) > 1 else 0
    title = parts[2] if len(parts) > 2 else name
    return {"num": chapter_num, "title": title}


# ─── Routes ────────────────────────────────────────────────────


@app.route("/")
def index():
    """Serve the main player page."""
    return send_from_directory("web", "index.html")


@app.route("/api/books")
def list_books():
    """List all audiobooks with metadata."""
    books = []
    if not os.path.exists(AUDIOBOOKS_DIR):
        return jsonify(books)

    for book_name in sorted(os.listdir(AUDIOBOOKS_DIR)):
        book_dir = os.path.join(AUDIOBOOKS_DIR, book_name)
        if not os.path.isdir(book_dir):
            continue

        mp3_files = sorted([
            f for f in os.listdir(book_dir)
            if f.endswith((".mp3", ".wav", ".m4b"))
        ])

        if not mp3_files:
            continue

        # Get total duration and size
        total_duration = 0
        total_size = 0
        for f in mp3_files:
            fp = os.path.join(book_dir, f)
            total_size += os.path.getsize(fp)
            total_duration += get_audio_duration(fp)

        books.append({
            "name": book_name,
            "display_name": book_name.replace("_", " "),
            "chapters": len(mp3_files),
            "total_duration": round(total_duration, 1),
            "total_size_mb": round(total_size / (1024 * 1024), 1),
        })

    return jsonify(books)


@app.route("/api/books/<book_name>/chapters")
def list_chapters(book_name):
    """List chapters for a specific book with durations."""
    book_dir = os.path.join(AUDIOBOOKS_DIR, book_name)
    if not os.path.isdir(book_dir):
        return jsonify({"error": "Book not found"}), 404

    mp3_files = sorted([
        f for f in os.listdir(book_dir)
        if f.endswith((".mp3", ".wav", ".m4b"))
    ])

    chapters = []
    for f in mp3_files:
        fp = os.path.join(book_dir, f)
        info = parse_chapter_filename(f)
        duration = get_audio_duration(fp)
        chapters.append({
            "filename": f,
            "num": info["num"],
            "title": info["title"],
            "duration": round(duration, 1),
            "size_mb": round(os.path.getsize(fp) / (1024 * 1024), 1),
        })

    return jsonify(chapters)


@app.route("/audio/<book_name>/<filename>")
def serve_audio(book_name, filename):
    """Serve audio files with Range header support for seeking."""
    book_dir = os.path.join(AUDIOBOOKS_DIR, book_name)
    file_path = os.path.join(book_dir, filename)

    if not os.path.exists(file_path):
        return "File not found", 404

    # Let Flask/Werkzeug handle Range requests
    return send_file(
        file_path,
        mimetype="audio/mpeg",
        conditional=True,
    )


# ─── Upload & Generate ─────────────────────────────────────────


@app.route("/api/upload", methods=["POST"])
def upload_book():
    """Upload a book file and start audiobook generation."""
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "No file selected"}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return jsonify({"error": f"Unsupported format: {ext}. Use .epub, .pdf, or .txt"}), 400

    # Save uploaded file
    safe_name = file.filename.replace(" ", "_")
    save_path = os.path.join(UPLOADS_DIR, safe_name)
    file.save(save_path)

    # Create job
    job_id = str(uuid.uuid4())[:8]
    book_name = os.path.splitext(safe_name)[0]
    jobs[job_id] = {
        "status": "starting",
        "book_name": book_name,
        "filename": safe_name,
        "progress_line": "Starting...",
        "log": [],
    }

    # Start generation in background thread
    thread = threading.Thread(
        target=_run_generation,
        args=(job_id, save_path),
        daemon=True,
    )
    thread.start()

    return jsonify({"job_id": job_id, "book_name": book_name}), 202


@app.route("/api/jobs/<job_id>")
def job_status(job_id):
    """Get the status and progress of a generation job."""
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404

    return jsonify({
        "job_id": job_id,
        "status": job["status"],
        "book_name": job["book_name"],
        "progress_line": job.get("progress_line", ""),
        "log": job.get("log", [])[-10:],  # Last 10 lines
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Audiobook Player Server")
    parser.add_argument("--port", type=int, default=5000, help="Port (default: 5000)")
    parser.add_argument("--host", default="127.0.0.1", help="Host (default: 127.0.0.1)")
    args = parser.parse_args()

    print(f"\n>>  Audiobook Player")
    print(f"    http://{args.host}:{args.port}")
    print(f"    Serving from: {AUDIOBOOKS_DIR}\n")

    app.run(host=args.host, port=args.port, debug=True, use_reloader=False)
