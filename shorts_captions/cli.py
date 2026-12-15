"""One command: a raw vertical video -> a short with animated captions.

    python -m shorts_captions my-video.mov

Steps, in order:
  1. transcribe locally, with word timestamps (cached)
  2. trim the silence before the first word (keeping 0.25 s)
  3. split the words into 3-5 word caption cards
  4. build the motion board (hook, highlighter, lists, tags, closing)
  5. draw the overlay frame by frame and lay it over the video with ffmpeg,
     treating the voice and normalizing loudness in the same pass
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import board as board_mod
from . import captions as cap
from . import media, safe_zones
from . import theme as theme_mod
from .render import Overlay

FPS = 30


def parse_mentions(values):
    """`--mention "Notion"` or `--mention "Notion=Plans everything"`."""
    terms, features = [], {}
    for v in values:
        term, _, feat = v.partition("=")
        term = term.strip()
        if term:
            terms.append(term)
            if feat.strip():
                features[term] = feat.strip()
    return terms, features


def build_parser():
    ap = argparse.ArgumentParser(
        prog="python -m shorts_captions",
        description="Turn a vertical talking video into a short with animated captions.")
    ap.add_argument("video", help="the raw vertical video (.mov, .mp4, ...)")
    ap.add_argument("--out", help="output file or folder (default: next to the video)")
    ap.add_argument("--theme", help="a theme.json with your colors and font")
    ap.add_argument("--language", help="en, es, ... (default: detected)")
    ap.add_argument("--name", default="", help="name on the closing card")
    ap.add_argument("--handle", default="", help="handle on the closing card, e.g. @you")
    ap.add_argument("--hook-text", help="write the opening title yourself")
    ap.add_argument("--mention", action="append", default=[], metavar="TERM[=LINE]",
                    help="a name to tag when you say it, optionally with a line under it "
                         "(repeatable). Common tools are detected on their own.")
    ap.add_argument("--no-mention", action="append", default=[], metavar="TERM",
                    help="never tag this term (repeatable)")
    for lane in ("hook", "toolbox", "checklist", "mentions", "closing", "highlight"):
        ap.add_argument(f"--no-{lane}", action="store_true", help=f"turn off the {lane} lane")
    ap.add_argument("--caption-top", type=int, help="y of the captions (default 1420)")
    ap.add_argument("--top-band", type=int, help="y of the graphics band (default 190)")
    ap.add_argument("--no-trim", action="store_true", help="keep the silence at the start")
    ap.add_argument("--lead", type=float, default=0.25,
                    help="seconds kept before the first word (default 0.25)")
    ap.add_argument("--audio", choices=("voice", "plain"), default="voice",
                    help="voice: gentle EQ + compression; plain: loudness only")
    ap.add_argument("--preview", action="store_true", help="faster, slightly softer render")
    ap.add_argument("--still", type=float, metavar="SECONDS",
                    help="save one frame at this time as a PNG instead of the video")
    ap.add_argument("--work", default="work", help="folder for the transcript cache")
    return ap


def plan(words, language, duration, a):
    """Everything up to the board, without touching ffmpeg. Returns
    (offset, board, bands, notes)."""
    offset = 0.0 if a.no_trim else media.trim_offset(words, lead=a.lead)
    shifted = cap.shift_words(words, offset)
    out_dur = round(duration - offset, 3)
    extra, features = parse_mentions(a.mention)
    terms = tuple(cap.DEFAULT_TOOLS) + tuple(extra)
    cards = cap.chunk_cards(shifted, terms=terms, language=language)
    bd = board_mod.build(
        cards, duration=out_dur, words=shifted, language=language, fps=FPS,
        name=a.name, handle=a.handle, hook=not a.no_hook, toolbox=not a.no_toolbox,
        checklist=not a.no_checklist, mentions=not a.no_mentions,
        closing=not a.no_closing, highlight=not a.no_highlight, terms=terms,
        features=features, exclude_terms=tuple(a.no_mention), hook_text=a.hook_text)
    bands, notes = safe_zones.clamp_bands({"caption_top": a.caption_top,
                                           "top_top": a.top_band})
    return offset, bd, bands, notes


def main(argv=None):
    a = build_parser().parse_args(argv)
    video = Path(a.video).expanduser().resolve()
    if not video.is_file():
        raise SystemExit(f"Can't find the video: {video}")
    if video.stat().st_size == 0:
        raise SystemExit(f"{video.name} is empty on disk. If it lives in iCloud or Dropbox, "
                         "download it first.")
    media.require_ffmpeg()
    try:
        theme = theme_mod.load(a.theme)
    except theme_mod.ThemeError as e:
        raise SystemExit(f"Theme problem: {e}")

    info = media.probe(video)
    if not info["video"]:
        raise SystemExit(f"{video.name} has no video track.")
    if not info["audio"]:
        raise SystemExit(f"{video.name} has no sound, so there's nothing to caption.")
    print(f"video      {video.name} · {info['duration']:.1f}s")

    from .transcribe import transcribe, vocab_prompt
    t0 = time.time()
    tr = transcribe(video, Path(a.work).expanduser() / video.stem, language=a.language,
                    vocab=vocab_prompt(parse_mentions(a.mention)[0]))
    words, language = tr["words"], a.language or tr["language"]
    if not words:
        raise SystemExit("No speech found in this video.")
    print(f"transcript {len(words)} words · language {language} · {time.time() - t0:.0f}s")

    offset, bd, bands, notes = plan(words, language, info["duration"], a)
    if offset:
        print(f"trim       {offset:.2f}s of silence cut from the start")
    print(f"captions   {len(bd['captions'])} cards")
    if bd["hook"]:
        print(f"hook       {bd['hook']['text']}")
    if bd["toolbox"]:
        print("toolbox    " + " · ".join(i["label"] for i in bd["toolbox"]["items"]))
    for run in bd["checklists"]:
        print("includes   " + " · ".join(i["label"] for i in run["items"]))
    if bd["mentions"]:
        print("tags       " + " · ".join(m["label"] for m in bd["mentions"]))
    for n in notes:
        print(f"note       {n}")

    work = Path(a.work).expanduser() / video.stem
    work.mkdir(parents=True, exist_ok=True)
    (work / "board.json").write_text(json.dumps(bd, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    overlay = Overlay(bd, theme, bands)

    if a.still is not None:
        out = Path(a.out).expanduser() if a.out else video.with_name(f"{video.stem} - still.png")
        from PIL import Image
        bg = work / "still-bg.png"
        media.grab_frame(video, offset + a.still, bg)
        img = Image.open(bg).convert("RGBA")
        img.alpha_composite(overlay.frame(a.still))
        img.convert("RGB").save(out)
        print(f"\ndone       {out}")
        return 0

    if a.out and Path(a.out).suffix.lower() in (".mp4", ".mov", ".m4v"):
        final = Path(a.out).expanduser()
        final.parent.mkdir(parents=True, exist_ok=True)
    else:
        out_dir = Path(a.out).expanduser() if a.out else video.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        final = media.next_version(out_dir, video.stem)

    t1 = time.time()
    print("render     drawing the overlay and encoding")
    media.compose(video, final, overlay.frames(), offset=offset, duration=bd["duration"],
                  fps=FPS, has_audio=True, voice=a.audio == "voice", preview=a.preview)
    print(f"\ndone       {final}  ({time.time() - t1:.0f}s to render)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
