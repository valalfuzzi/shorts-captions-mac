"""Local transcription with word timestamps (mlx-whisper, Apple Silicon).

Three rules:

* The audio is cut into 10-minute pieces first. A long file in one go
  doesn't fit in memory next to the model; macOS starts swapping and the run
  never ends. In pieces, memory stays flat.
* After the first download, the model loads from its local folder with
  HF_HUB_OFFLINE=1, so it never asks the internet again.
* Word timestamps are slow: expect about 1x real time (a 2-minute video
  takes about 2 minutes). Captions need them, so there's no way around it.

The audio never leaves your Mac.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

MODEL_REPO = "mlx-community/whisper-large-v3-turbo"
CHUNK_S = 600


def local_snapshot() -> str | None:
    """Path to the downloaded model, if it's already on this Mac."""
    root = os.environ.get("HF_HOME", os.path.expanduser("~/.cache/huggingface"))
    hits = sorted(glob.glob(os.path.join(
        root, "hub", "models--" + MODEL_REPO.replace("/", "--"), "snapshots", "*")))
    for h in reversed(hits):
        if os.path.isfile(os.path.join(h, "config.json")) or os.path.isfile(
                os.path.join(h, "weights.npz")) or glob.glob(os.path.join(h, "*.safetensors")):
            return h
    return None


def model_path() -> str:
    """The local snapshot (offline from then on), or the repo name to download
    it once (about 1.6 GB)."""
    snap = local_snapshot()
    if snap:
        os.environ["HF_HUB_OFFLINE"] = "1"
        return snap
    print("model      first run: downloading the Whisper model (~1.6 GB, once)")
    return MODEL_REPO


def chunk_offsets(duration: float, seconds: int = CHUNK_S) -> list[float]:
    """Start time of each piece."""
    n = max(1, int(-(-duration // seconds)))
    return [float(i * seconds) for i in range(n)]


def words_from_result(result: dict, offset: float = 0.0) -> list[dict]:
    """mlx-whisper's segments -> a flat word list on the full-file clock."""
    out = []
    for seg in result.get("segments", []):
        for w in seg.get("words") or []:
            text = (w.get("word") or "").strip()
            if not text:
                continue
            out.append({"text": text, "start": round(float(w["start"]) + offset, 3),
                        "end": round(float(w["end"]) + offset, 3)})
    return out


def vocab_prompt(names) -> str | None:
    """The names to spell right, written as a finished sentence.

    Whisper copies the style of its prompt: a bare list with no full stop makes
    it stop writing full stops, and the list detector needs them."""
    names = [n.strip() for n in names if n and n.strip()]
    return ", ".join(names) + "." if names else None


def _fingerprint(video: Path, vocab: str | None = None) -> str:
    """Same file, same vocabulary -> same key. A new --mention list means a new
    transcript, because the vocabulary changes how names are spelled."""
    st = video.stat()
    raw = f"{video.resolve()}|{st.st_size}|{st.st_mtime}|{vocab or ''}"
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def transcribe(video: Path, work: Path, *, language: str | None = None,
               vocab: str | None = None, run=None) -> dict:
    """{"language": "en", "words": [...]}. Cached in `work`, so an unchanged
    video is never transcribed twice. `run` replaces mlx_whisper.transcribe
    (tests pass a stub)."""
    work.mkdir(parents=True, exist_ok=True)
    cache = work / f"transcript-{_fingerprint(video, vocab)}.json"
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if not language or data.get("language") == language:
            return data

    if run is None:
        path = model_path()
        import mlx_whisper

        def run(audio, **kw):
            return mlx_whisper.transcribe(audio, path_or_hf_repo=path, **kw)

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1",
                        "-ar", "16000", "-c:a", "pcm_s16le", str(wav)], check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-f", "segment",
                        "-segment_time", str(CHUNK_S), "-c", "copy",
                        str(Path(tmp) / "c_%03d.wav")], check=True)
        parts = sorted(Path(tmp).glob("c_*.wav"))
        words, lang = [], language
        for i, part in enumerate(parts):
            print(f"transcribe piece {i + 1}/{len(parts)} (about 1x real time)", flush=True)
            r = run(str(part), word_timestamps=True, language=lang,
                    initial_prompt=vocab, verbose=None)
            lang = lang or r.get("language")
            words += words_from_result(r, offset=i * CHUNK_S)

    data = {"language": lang or "en", "words": words}
    cache.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data
