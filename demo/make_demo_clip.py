"""Make the synthetic test clip used for the demo GIF.

No real person, no real recording: a cartoon presenter drawn with Pillow,
voiced by macOS `say` reading an invented script. The script is written to
trigger every lane: a list of sentences that start the same way (toolbox),
a list inside one sentence (includes), a named tool (tag) and a goodbye
(closing card). It also starts with a second of silence, so the trim shows.

    python demo/make_demo_clip.py            # writes work/demo/demo-raw.mp4
    python -m shorts_captions work/demo/demo-raw.mp4 --name "Your Name" \
        --handle "@yourhandle" --mention "Google Drive=Every file in one place"

The Spanish one:

    python demo/make_demo_clip.py --lang es --out work/demo-es/demo-raw.mp4
    python -m shorts_captions work/demo-es/demo-raw.mp4 --language es \
        --name "Tu Nombre" --handle "@tuusuario" --mention Notion --mention Figma \
        --mention CapCut --mention "Google Drive=Todo en un solo lugar"
"""
from __future__ import annotations

import argparse
import math
import subprocess
import tempfile
import wave
from array import array
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
W, H, FPS = 1080, 1920, 30
LEAD_SILENCE = 1.2

SCRIPT = (
    "Here's how I make a week of videos in one afternoon. "
    "Use Notion to plan. Use Figma to design. Use CapCut to edit. "
    "My filming kit is a tripod, a microphone, a softbox and a notebook. "
    "Then everything goes to Google Drive. "
    "See you next week. Bye!"
)

SCRIPT_ES = (
    "Así hago los videos de toda una semana en una sola tarde. "
    "Usa Notion para planear. Usa Figma para diseñar. Usa CapCut para editar. "
    "Mi kit es un trípode, un micrófono, una lámpara y una libreta. "
    "Después todo va a Google Drive. "
    "Nos vemos la próxima semana. ¡Chao!"
)


def speak(text: str, voice: str, rate: int, out_wav: Path):
    with tempfile.TemporaryDirectory() as tmp:
        aiff = Path(tmp) / "v.aiff"
        subprocess.run(["say", "-v", voice, "-r", str(rate), "-o", str(aiff), text], check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", str(LEAD_SILENCE),
                        "-i", "anullsrc=r=48000:cl=mono", "-i", str(aiff), "-filter_complex",
                        "[1:a]aresample=48000,aformat=channel_layouts=mono[v];"
                        "[0:a][v]concat=n=2:v=0:a=1,volume=0.55,apad=pad_dur=0.6[a]",
                        "-map", "[a]", "-c:a", "pcm_s16le", str(out_wav)], check=True)


def loudness_per_frame(wav_path: Path) -> list[float]:
    """0..1 mouth opening per video frame, from the voice's RMS."""
    with wave.open(str(wav_path)) as w:
        rate = w.getframerate()
        samples = array("h", w.readframes(w.getnframes()))
    hop = rate // FPS
    vals = []
    for i in range(0, len(samples), hop):
        chunk = samples[i:i + hop]
        if not chunk:
            break
        vals.append(math.sqrt(sum(s * s for s in chunk) / len(chunk)))
    ref = sorted(vals)[int(len(vals) * 0.95)] or 1.0
    out, prev = [], 0.0
    for v in vals:
        x = min(1.0, v / ref)
        prev = prev * 0.45 + x * 0.55          # smooth, so the mouth doesn't flicker
        out.append(prev)
    return out


def background() -> Image.Image:
    img = Image.new("RGB", (W, H))
    top, bot = (250, 226, 210), (236, 190, 172)
    d = ImageDraw.Draw(img)
    for y in range(H):
        p = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * p) for a, b in zip(top, bot)))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse((-260, -200, 620, 680), fill=(255, 245, 225, 150))
    g.ellipse((640, 1150, 1400, 1900), fill=(214, 150, 140, 90))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    img = Image.alpha_composite(img.convert("RGBA"), glow)
    d = ImageDraw.Draw(img)
    # a shelf with two books and a plant, out of focus
    shelf = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    s = ImageDraw.Draw(shelf)
    s.rectangle((690, 760, 1080, 782), fill=(196, 140, 112, 255))
    s.rectangle((730, 620, 772, 760), fill=(108, 91, 255, 230))
    s.rectangle((780, 650, 818, 760), fill=(255, 180, 200, 230))
    s.rounded_rectangle((900, 680, 980, 760), radius=10, fill=(200, 120, 90, 255))
    for cx, cy, r in ((925, 650, 40), (965, 635, 38), (945, 600, 42), (905, 615, 30)):
        s.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(110, 170, 120, 255))
    shelf = shelf.filter(ImageFilter.GaussianBlur(6))
    img.alpha_composite(shelf)
    return img


def presenter(t: float, mouth: float, blink: bool) -> Image.Image:
    """A flat cartoon presenter. Head between y~560 and y~1050."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    bob = 7 * math.sin(2 * math.pi * t / 2.6)
    sway = 5 * math.sin(2 * math.pi * t / 4.1)
    cx, cy = 540 + sway, 900 + bob
    skin, hair, sweater = (233, 176, 142), (52, 36, 32), (61, 74, 122)
    # body
    d.rounded_rectangle((cx - 400, cy + 330, cx + 400, H + 200), radius=220, fill=sweater)
    d.rectangle((cx - 62, cy + 170, cx + 62, cy + 360), fill=(214, 156, 124))
    d.pieslice((cx - 120, cy + 270, cx + 120, cy + 420), 0, 180, fill=(214, 156, 124))
    # hair behind
    d.ellipse((cx - 205, cy - 250, cx + 205, cy + 200), fill=hair)
    d.rounded_rectangle((cx - 205, cy - 60, cx + 205, cy + 250), radius=80, fill=hair)
    # ears and face
    d.ellipse((cx - 190, cy - 10, cx - 140, cy + 70), fill=skin)
    d.ellipse((cx + 140, cy - 10, cx + 190, cy + 70), fill=skin)
    d.ellipse((cx - 165, cy - 200, cx + 165, cy + 215), fill=skin)
    # bangs
    d.chord((cx - 175, cy - 255, cx + 175, cy + 10), 180, 360, fill=hair)
    d.ellipse((cx - 20, cy - 175, cx + 190, cy - 75), fill=hair)
    # cheeks
    blush = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    b = ImageDraw.Draw(blush)
    b.ellipse((cx - 125, cy + 70, cx - 55, cy + 115), fill=(240, 120, 130, 110))
    b.ellipse((cx + 55, cy + 70, cx + 125, cy + 115), fill=(240, 120, 130, 110))
    layer.alpha_composite(blush.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(layer)
    # brows and eyes
    for ex in (cx - 70, cx + 70):
        d.arc((ex - 34, cy - 72, ex + 34, cy - 30), 200, 340, fill=hair, width=9)
        if blink:
            d.line((ex - 20, cy + 10, ex + 20, cy + 10), fill=(40, 28, 26), width=7)
        else:
            d.ellipse((ex - 17, cy - 12, ex + 17, cy + 30), fill=(40, 28, 26))
            d.ellipse((ex - 4, cy - 4, ex + 6, cy + 6), fill=(255, 255, 255))
    # mouth opens with the voice
    mw, mh = 64 + 10 * mouth, 8 + 52 * mouth
    my = cy + 120
    if mouth < 0.08:
        d.arc((cx - 40, my - 22, cx + 40, my + 14), 20, 160, fill=(122, 46, 46), width=7)
    else:
        d.rounded_rectangle((cx - mw / 2, my - mh / 2, cx + mw / 2, my + mh / 2),
                            radius=int(min(mw, mh) / 2), fill=(122, 46, 46))
        if mh > 26:
            d.ellipse((cx - mw / 3, my + mh / 2 - 18, cx + mw / 3, my + mh / 2 - 2),
                      fill=(214, 110, 110))
    return layer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="work/demo/demo-raw.mp4")
    ap.add_argument("--lang", choices=("en", "es"), default="en")
    ap.add_argument("--voice", help="a macOS voice (default: Samantha, or Paulina for es)")
    ap.add_argument("--rate", type=int, default=172)
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wav = out.with_suffix(".wav")
    voice = a.voice or ("Paulina" if a.lang == "es" else "Samantha")
    speak(SCRIPT_ES if a.lang == "es" else SCRIPT, voice, a.rate, wav)
    mouth = loudness_per_frame(wav)
    bg = background()
    n = len(mouth)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
           "-c:a", "aac", "-b:a", "160k", "-shortest", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        t = i / FPS
        blink = (t % 3.4) < 0.12
        frame = bg.copy()
        frame.alpha_composite(presenter(t, mouth[i], blink))
        proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()
    print(f"wrote {out} ({n / FPS:.1f}s)")


if __name__ == "__main__":
    main()
