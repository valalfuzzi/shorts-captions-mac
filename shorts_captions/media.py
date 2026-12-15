"""ffmpeg and ffprobe: read the video, trim, treat the voice, lay the overlay on top."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .safe_zones import H, W

# A voice curve, not a rescue. Phone and webcam recordings tend to be quiet
# rather than noisy, and heavy denoise costs tone without buying clarity
# (the compressor lifts the noise floor along with the voice). So the denoise
# is light and the work is tonal:
#   highpass 80 Hz     rumble and handling noise
#   afftdn             a little hiss, gently
#   -2.5 dB @ 420 Hz   the boxy sound of a close mic
#   +3 dB @ 3 kHz      presence, which phone speakers lack
#   compressor         evens out loud and soft words without pumping
# Loudness normalization (-14 LUFS, what the short-video apps aim for) runs
# after this in the same pass.
VOICE_CHAIN = ("highpass=f=80,afftdn=nr=7:nf=-48,"
               "equalizer=f=420:t=q:w=1.3:g=-2.5,"
               "equalizer=f=3000:t=q:w=1.1:g=3,"
               "acompressor=threshold=-25dB:ratio=3:attack=6:release=180")
LOUDNORM = "loudnorm=I=-14:TP=-1.5:LRA=11"


def require_ffmpeg():
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise SystemExit(f"{tool} isn't installed. Run: brew install ffmpeg")


def probe(video: Path) -> dict:
    """Duration and whether there's an audio track."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
         "-of", "json", str(video)], capture_output=True, text=True, check=True)
    data = json.loads(out.stdout)
    kinds = {s.get("codec_type") for s in data.get("streams", [])}
    return {"duration": float(data["format"]["duration"]), "audio": "audio" in kinds,
            "video": "video" in kinds}


def trim_offset(words: list[dict], lead: float = 0.25, min_trim: float = 0.3) -> float:
    """Seconds to cut from the start: the silence before the first word, minus
    `lead` seconds kept so the first word doesn't clip. Under `min_trim`
    seconds it isn't worth a cut and nothing is trimmed."""
    if not words:
        return 0.0
    cut = float(words[0]["start"]) - lead
    return round(cut, 3) if cut > min_trim else 0.0


def audio_filter(voice: bool) -> str:
    return ",".join(x for x in (VOICE_CHAIN if voice else "", LOUDNORM,
                                "aresample=48000") if x)


def compose_cmd(source: Path, out: Path, *, offset: float, duration: float, fps: int,
                has_audio: bool, voice: bool, preview: bool) -> list[str]:
    """The ffmpeg command that reads overlay frames from stdin."""
    vf = (f"[0:v]fps={fps},scale={W}:{H}:force_original_aspect_ratio=increase,"
          f"crop={W}:{H},setsar=1[bg];"
          f"[bg][1:v]overlay=0:0:format=auto,format=yuv420p[v]")
    if has_audio:
        vf += f";[0:a]{audio_filter(voice)}[a]"
    cmd = ["ffmpeg", "-y", "-v", "error", "-stats"]
    if offset > 0:
        cmd += ["-ss", f"{offset:.3f}"]
    cmd += ["-i", str(source),
            "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(fps),
            "-i", "-",
            "-filter_complex", vf, "-map", "[v]"]
    if has_audio:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", "23" if preview else "18",
            "-preset", "veryfast" if preview else "medium",
            "-t", f"{duration:.3f}", "-movflags", "+faststart", str(out)]
    return cmd


def compose(source: Path, out: Path, frames, **kw):
    """Run ffmpeg and feed it the overlay frames."""
    cmd = compose_cmd(source, out, **kw)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for buf in frames:
            proc.stdin.write(buf)
    except BrokenPipeError:
        pass
    finally:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
    if proc.wait() != 0:
        raise SystemExit("ffmpeg failed while making the video (see the message above).")


def grab_frame(source: Path, t: float, out_png: Path):
    """One frame of the source at `t` seconds, cropped to 1080x1920."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(source),
                    "-frames:v", "1", "-vf",
                    f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                    str(out_png)], check=True)


def next_version(out_dir: Path, stem: str) -> Path:
    """`<stem> - short.mp4`, then `- short v2.mp4`, ... A run never overwrites
    the one before it."""
    first = out_dir / f"{stem} - short.mp4"
    if not first.exists():
        return first
    n = 2
    while (out_dir / f"{stem} - short v{n}.mp4").exists():
        n += 1
    return out_dir / f"{stem} - short v{n}.mp4"
