/**
 * Audiobook Player — Client-Side Logic
 * Handles audio playback, chapter navigation, progress tracking,
 * and keyboard shortcuts.
 */

// ─── State ──────────────────────────────────────────────────────

const state = {
    currentBook: null,
    chapters: [],
    currentChapterIndex: 0,
    isPlaying: false,
    isSeeking: false,
};

// ─── DOM References ─────────────────────────────────────────────

const $ = (id) => document.getElementById(id);
const audio = $("audio-player");

const views = {
    library: $("library-view"),
    player: $("player-view"),
};

const dom = {
    libraryGrid: $("library-grid"),
    libraryLoading: $("library-loading"),
    bookTitle: $("book-title"),
    chapterList: $("chapter-list"),
    chapterCount: $("chapter-count"),
    chapterLabel: $("chapter-label"),
    chapterTitle: $("chapter-title"),
    timeCurrent: $("time-current"),
    timeRemaining: $("time-remaining"),
    progressPlayed: $("progress-played"),
    progressBuffered: $("progress-buffered"),
    progressHandle: $("progress-handle"),
    progressContainer: $("progress-container"),
    btnPlay: $("btn-play"),
    btnPrev: $("btn-prev"),
    btnNext: $("btn-next"),
    btnRewind: $("btn-rewind"),
    btnForward: $("btn-forward"),
    speedSelect: $("speed-select"),
    volumeSlider: $("volume-slider"),
    backBtn: $("back-btn"),
};

// ─── Utility Functions ──────────────────────────────────────────

function formatTime(seconds) {
    if (!seconds || isNaN(seconds)) return "0:00";
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    if (h > 0) {
        return `${h}:${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
    }
    return `${m}:${s.toString().padStart(2, "0")}`;
}

function formatDuration(seconds) {
    if (!seconds) return "0m";
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
}

function showView(name) {
    Object.values(views).forEach((v) => v.classList.remove("active"));
    views[name].classList.add("active");
}

// ─── LocalStorage Progress ──────────────────────────────────────

function saveProgress() {
    if (!state.currentBook) return;
    const key = `audiobook_${state.currentBook}`;
    const data = {
        chapterIndex: state.currentChapterIndex,
        currentTime: audio.currentTime,
        speed: audio.playbackRate,
        volume: audio.volume,
        updatedAt: Date.now(),
    };
    localStorage.setItem(key, JSON.stringify(data));
}

function loadProgress() {
    if (!state.currentBook) return null;
    const key = `audiobook_${state.currentBook}`;
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    try {
        return JSON.parse(raw);
    } catch {
        return null;
    }
}

function getBookProgress(bookName) {
    const key = `audiobook_${bookName}`;
    const raw = localStorage.getItem(key);
    if (!raw) return 0;
    try {
        const data = JSON.parse(raw);
        return data.chapterIndex || 0;
    } catch {
        return 0;
    }
}

// ─── Library ────────────────────────────────────────────────────

async function loadLibrary() {
    dom.libraryLoading.style.display = "flex";

    try {
        const res = await fetch("/api/books");
        const books = await res.json();

        dom.libraryGrid.innerHTML = "";

        if (books.length === 0) {
            dom.libraryGrid.innerHTML = `
                <div class="empty-state">
                    <span class="empty-icon">📚</span>
                    <h2>No audiobooks found</h2>
                    <p>Generate an audiobook using the CLI first:<br>
                    <code>python cli.py book.epub</code></p>
                </div>
            `;
            return;
        }

        books.forEach((book) => {
            const progress = getBookProgress(book.name);
            const progressPercent = book.chapters > 0
                ? Math.round((progress / book.chapters) * 100)
                : 0;

            const card = document.createElement("div");
            card.className = "book-card";
            card.onclick = () => openBook(book.name);
            card.innerHTML = `
                <span class="book-icon">📖</span>
                <div class="book-name">${book.display_name}</div>
                <div class="book-meta">
                    <span>📑 ${book.chapters} chapters</span>
                    <span>⏱ ${formatDuration(book.total_duration)}</span>
                    <span>💾 ${book.total_size_mb} MB</span>
                </div>
                ${progressPercent > 0 ? `
                    <div class="book-progress">
                        <div class="book-progress-bar" style="width: ${progressPercent}%"></div>
                    </div>
                ` : ""}
            `;
            dom.libraryGrid.appendChild(card);
        });
    } catch (err) {
        dom.libraryGrid.innerHTML = `
            <div class="empty-state">
                <span class="empty-icon">⚠️</span>
                <h2>Failed to load library</h2>
                <p>${err.message}</p>
            </div>
        `;
    }
}

// ─── Open Book ──────────────────────────────────────────────────

async function openBook(bookName) {
    state.currentBook = bookName;
    dom.bookTitle.textContent = bookName.replace(/_/g, " ");

    try {
        const res = await fetch(`/api/books/${bookName}/chapters`);
        state.chapters = await res.json();

        // Build chapter list
        dom.chapterList.innerHTML = "";
        dom.chapterCount.textContent = `${state.chapters.length} chapters`;

        state.chapters.forEach((ch, i) => {
            const li = document.createElement("li");
            li.onclick = () => playChapter(i);
            li.innerHTML = `
                <span class="ch-num">${ch.num}</span>
                <div class="ch-info">
                    <div class="ch-title">${ch.title}</div>
                    <div class="ch-duration">${formatDuration(ch.duration)}</div>
                </div>
            `;
            dom.chapterList.appendChild(li);
        });

        // Restore progress
        const saved = loadProgress();
        const startIndex = saved ? saved.chapterIndex : 0;

        if (saved) {
            if (saved.speed) {
                audio.playbackRate = saved.speed;
                dom.speedSelect.value = saved.speed;
            }
            if (saved.volume !== undefined) {
                audio.volume = saved.volume;
                dom.volumeSlider.value = saved.volume;
            }
        }

        showView("player");
        playChapter(startIndex, saved ? saved.currentTime : 0);
    } catch (err) {
        alert(`Failed to load chapters: ${err.message}`);
    }
}

// ─── Playback ───────────────────────────────────────────────────

function playChapter(index, startTime = 0) {
    if (index < 0 || index >= state.chapters.length) return;

    state.currentChapterIndex = index;
    const chapter = state.chapters[index];

    // Update UI
    dom.chapterLabel.textContent = `Chapter ${chapter.num}`;
    dom.chapterTitle.textContent = chapter.title;

    // Highlight active chapter in sidebar
    const items = dom.chapterList.querySelectorAll("li");
    items.forEach((li, i) => {
        li.classList.toggle("active", i === index);
    });

    // Scroll active chapter into view
    if (items[index]) {
        items[index].scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    // Load audio
    audio.src = `/audio/${state.currentBook}/${chapter.filename}`;
    audio.currentTime = startTime;
    audio.play().then(() => {
        state.isPlaying = true;
        updatePlayButton();
    }).catch(() => {
        // Autoplay blocked — user needs to click play
        state.isPlaying = false;
        updatePlayButton();
    });

    saveProgress();
}

function togglePlay() {
    if (audio.paused) {
        audio.play();
        state.isPlaying = true;
    } else {
        audio.pause();
        state.isPlaying = false;
    }
    updatePlayButton();
}

function updatePlayButton() {
    const iconPlay = dom.btnPlay.querySelector(".icon-play");
    const iconPause = dom.btnPlay.querySelector(".icon-pause");
    if (state.isPlaying) {
        iconPlay.style.display = "none";
        iconPause.style.display = "block";
    } else {
        iconPlay.style.display = "block";
        iconPause.style.display = "none";
    }
}

function nextChapter() {
    if (state.currentChapterIndex < state.chapters.length - 1) {
        playChapter(state.currentChapterIndex + 1);
    }
}

function prevChapter() {
    // If more than 3s into chapter, restart it; otherwise go to previous
    if (audio.currentTime > 3 && state.currentChapterIndex > 0) {
        audio.currentTime = 0;
    } else if (state.currentChapterIndex > 0) {
        playChapter(state.currentChapterIndex - 1);
    } else {
        audio.currentTime = 0;
    }
}

function skip(seconds) {
    audio.currentTime = Math.max(0, Math.min(audio.duration, audio.currentTime + seconds));
}

// ─── Progress Bar ───────────────────────────────────────────────

function updateProgress() {
    if (state.isSeeking || !audio.duration) return;

    const pct = (audio.currentTime / audio.duration) * 100;
    dom.progressPlayed.style.width = `${pct}%`;
    dom.progressHandle.style.left = `${pct}%`;
    dom.timeCurrent.textContent = formatTime(audio.currentTime);
    dom.timeRemaining.textContent = `-${formatTime(audio.duration - audio.currentTime)}`;
}

function updateBuffered() {
    if (!audio.duration || !audio.buffered.length) return;
    const bufferedEnd = audio.buffered.end(audio.buffered.length - 1);
    const pct = (bufferedEnd / audio.duration) * 100;
    dom.progressBuffered.style.width = `${pct}%`;
}

function seekFromEvent(e) {
    const bar = dom.progressContainer.querySelector(".progress-bar");
    const rect = bar.getBoundingClientRect();
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const pct = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));

    // Update visuals immediately (smooth drag)
    dom.progressPlayed.style.width = `${pct * 100}%`;
    dom.progressHandle.style.left = `${pct * 100}%`;

    // Show time preview while dragging
    if (audio.duration) {
        const previewTime = pct * audio.duration;
        dom.timeCurrent.textContent = formatTime(previewTime);
        dom.timeRemaining.textContent = `-${formatTime(audio.duration - previewTime)}`;
    }

    state.seekPct = pct;
}

function commitSeek() {
    if (state.seekPct !== undefined && audio.duration) {
        audio.currentTime = state.seekPct * audio.duration;
        state.seekPct = undefined;
        saveProgress();
    }
}

// Progress bar interaction — mouse
dom.progressContainer.addEventListener("mousedown", (e) => {
    state.isSeeking = true;
    seekFromEvent(e);
});

document.addEventListener("mousemove", (e) => {
    if (state.isSeeking) seekFromEvent(e);
});

document.addEventListener("mouseup", () => {
    if (state.isSeeking) {
        state.isSeeking = false;
        commitSeek();
    }
});

// Progress bar interaction — touch (mobile)
dom.progressContainer.addEventListener("touchstart", (e) => {
    state.isSeeking = true;
    seekFromEvent(e);
}, { passive: true });

document.addEventListener("touchmove", (e) => {
    if (state.isSeeking) seekFromEvent(e);
}, { passive: true });

document.addEventListener("touchend", () => {
    if (state.isSeeking) {
        state.isSeeking = false;
        commitSeek();
    }
});

// ─── Audio Events ───────────────────────────────────────────────

audio.addEventListener("timeupdate", () => {
    updateProgress();
    // Save progress every 5 seconds
    if (Math.floor(audio.currentTime) % 5 === 0) {
        saveProgress();
    }
});

audio.addEventListener("progress", updateBuffered);
audio.addEventListener("loadedmetadata", updateProgress);

audio.addEventListener("ended", () => {
    state.isPlaying = false;
    updatePlayButton();
    // Auto-advance to next chapter
    if (state.currentChapterIndex < state.chapters.length - 1) {
        nextChapter();
    }
});

audio.addEventListener("pause", () => {
    state.isPlaying = false;
    updatePlayButton();
    saveProgress();
});

audio.addEventListener("play", () => {
    state.isPlaying = true;
    updatePlayButton();
});

// ─── Button Events ──────────────────────────────────────────────

dom.btnPlay.addEventListener("click", togglePlay);
dom.btnNext.addEventListener("click", nextChapter);
dom.btnPrev.addEventListener("click", prevChapter);
dom.btnRewind.addEventListener("click", () => skip(-15));
dom.btnForward.addEventListener("click", () => skip(15));

dom.speedSelect.addEventListener("change", (e) => {
    audio.playbackRate = parseFloat(e.target.value);
    saveProgress();
});

dom.volumeSlider.addEventListener("input", (e) => {
    audio.volume = parseFloat(e.target.value);
    saveProgress();
});

dom.backBtn.addEventListener("click", () => {
    audio.pause();
    saveProgress();
    state.isPlaying = false;
    updatePlayButton();
    showView("library");
    loadLibrary(); // Refresh to show updated progress
});

// ─── Keyboard Shortcuts ─────────────────────────────────────────

document.addEventListener("keydown", (e) => {
    // Don't trigger shortcuts when typing in inputs
    if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;

    // Only handle shortcuts in player view
    if (!views.player.classList.contains("active")) return;

    switch (e.code) {
        case "Space":
            e.preventDefault();
            togglePlay();
            break;
        case "ArrowLeft":
            e.preventDefault();
            skip(-15);
            break;
        case "ArrowRight":
            e.preventDefault();
            skip(15);
            break;
        case "ArrowUp":
            e.preventDefault();
            audio.volume = Math.min(1, audio.volume + 0.1);
            dom.volumeSlider.value = audio.volume;
            saveProgress();
            break;
        case "ArrowDown":
            e.preventDefault();
            audio.volume = Math.max(0, audio.volume - 0.1);
            dom.volumeSlider.value = audio.volume;
            saveProgress();
            break;
        case "KeyN":
            nextChapter();
            break;
        case "KeyP":
            prevChapter();
            break;
    }
});

// ─── Init ───────────────────────────────────────────────────────

loadLibrary();


// ─── Upload & Generation ────────────────────────────────────────

const uploadBtn = $("upload-btn");
const fileInput = $("file-input");
const modal = $("upload-modal");
const modalTitle = $("modal-title");
const modalBookName = $("modal-book-name");
const modalProgressFill = $("modal-progress-fill");
const modalStatus = $("modal-status");
const modalLog = $("modal-log");
const modalCloseBtn = $("modal-close-btn");
const modalBgBtn = $("modal-bg-btn");
const genBar = $("generation-bar");
const genBarText = $("generation-bar-text");
const genBarBtn = $("generation-bar-btn");

let activeJobId = null;

uploadBtn.addEventListener("click", () => fileInput.click());

fileInput.addEventListener("change", async () => {
    const file = fileInput.files[0];
    if (!file) return;

    // Show modal immediately
    modalTitle.textContent = "\ud83d\udcda Generating Audiobook";
    modalBookName.textContent = file.name;
    modalStatus.textContent = "Uploading...";
    modalStatus.className = "modal-status";
    modalLog.textContent = "";
    modalProgressFill.style.width = "0%";
    modalProgressFill.classList.add("indeterminate");
    modalCloseBtn.style.display = "none";
    modalBgBtn.style.display = "block";
    modal.style.display = "flex";

    try {
        // Upload file
        const formData = new FormData();
        formData.append("file", file);

        const resp = await fetch("/api/upload", { method: "POST", body: formData });
        const data = await resp.json();

        if (!resp.ok) {
            showModalError(data.error || "Upload failed");
            return;
        }

        activeJobId = data.job_id;
        modalStatus.textContent = "Starting generation...";
        modalBookName.textContent = data.book_name.replace(/_/g, " ");

        // Show generation bar in library
        genBar.style.display = "block";
        genBar.className = "generation-bar";
        genBarText.textContent = `Generating: ${data.book_name.replace(/_/g, " ")}...`;

        // Poll for progress
        pollJob(data.job_id);

    } catch (err) {
        showModalError("Network error: " + err.message);
    }

    // Reset file input so same file can be re-uploaded
    fileInput.value = "";
});

function pollJob(jobId) {
    const interval = setInterval(async () => {
        try {
            const resp = await fetch(`/api/jobs/${jobId}`);

            if (resp.status === 404) {
                clearInterval(interval);
                showModalError("Server restarted \u2014 job lost. Please try uploading again.");
                genBar.style.display = "none";
                activeJobId = null;
                return;
            }

            const job = await resp.json();

            // Update modal (if visible)
            modalStatus.textContent = job.progress_line || "Processing...";
            if (job.log && job.log.length > 0) {
                modalLog.textContent = job.log.join("\n");
                modalLog.scrollTop = modalLog.scrollHeight;
            }

            // Update generation bar
            genBarText.textContent = `Generating: ${job.book_name.replace(/_/g, " ")} \u2014 ${job.progress_line || "Processing..."}`;

            if (job.status === "done") {
                clearInterval(interval);
                activeJobId = null;

                // Update modal
                modalProgressFill.classList.remove("indeterminate");
                modalProgressFill.style.width = "100%";
                modalStatus.textContent = "\u2713 Audiobook generated successfully!";
                modalStatus.className = "modal-status done";
                modalCloseBtn.style.display = "block";
                modalBgBtn.style.display = "none";

                // Update generation bar
                genBar.className = "generation-bar done";
                genBarText.textContent = `\u2713 ${job.book_name.replace(/_/g, " ")} is ready!`;
                genBarBtn.textContent = "View";

                // Auto-refresh library
                loadLibrary();

                // Auto-hide bar after 10s
                setTimeout(() => { genBar.style.display = "none"; }, 10000);

            } else if (job.status === "error") {
                clearInterval(interval);
                activeJobId = null;
                showModalError(job.progress_line || "Generation failed");
                genBar.style.display = "none";
            }

        } catch (err) {
            // Network error, keep polling
        }
    }, 2000);
}

function showModalError(message) {
    modalProgressFill.classList.remove("indeterminate");
    modalProgressFill.style.width = "0%";
    modalStatus.textContent = "\u2717 " + message;
    modalStatus.className = "modal-status error";
    modalCloseBtn.style.display = "block";
    modalCloseBtn.textContent = "Close";
    modalBgBtn.style.display = "none";
}

// "Run in Background" — dismiss modal, keep generation running
modalBgBtn.addEventListener("click", () => {
    modal.style.display = "none";
});

// "Show Progress" on generation bar — reopen modal
genBarBtn.addEventListener("click", () => {
    modal.style.display = "flex";
});

modalCloseBtn.addEventListener("click", () => {
    modal.style.display = "none";
    // Refresh library to show the new book
    loadLibrary();
});
