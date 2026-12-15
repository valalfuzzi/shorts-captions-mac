"""Where things may go on a 1080x1920 frame.

The rule: graphics in the top band, captions in the lower band, and nothing
under the parts of the screen that TikTok, Reels and Shorts cover with their
own buttons and text.

  * The status bar and top icons cover roughly the top 150 px.
  * The caption, handle and buttons cover roughly the bottom 320 px, so
    captions must end above y = 1600.
  * The like/comment/share column covers the right edge, so text keeps an
    84 px margin on both sides.

The bands are fixed margins on purpose. If your face sits where the captions
go, move the band with --caption-top (or film a step further back).
"""
from __future__ import annotations

W, H = 1080, 1920

TOP_MIN = 150             # nothing above this
CAPTION_BOTTOM_MAX = 1600  # captions end above this
SIDE = 84                  # left/right margin

# Rendered heights (px), used to keep each band inside the limits.
HEIGHTS = {"caption": 170, "hook": 300, "top": 440, "closing": 220}

DEFAULT_BANDS = {"caption_top": 1420, "hook_top": 200, "top_top": 190,
                 "closing_top": 240}


def clamp_bands(requested: dict | None = None) -> tuple[dict, list[str]]:
    """Merge requested bands over the defaults and keep them in the safe area.

    Returns (bands, notes). Notes explain any band that had to move.
    """
    req = dict(requested or {})
    bands = {**DEFAULT_BANDS, **{k: v for k, v in req.items() if v is not None}}
    notes = []

    cap_max = CAPTION_BOTTOM_MAX - HEIGHTS["caption"]
    cap = int(bands["caption_top"])
    fixed = max(TOP_MIN, min(cap, cap_max))
    if fixed != cap:
        notes.append(f"Moved captions to y={fixed} so the app's buttons don't cover them.")
    bands["caption_top"] = fixed

    for key, lane in (("hook_top", "hook"), ("top_top", "top"), ("closing_top", "closing")):
        v = int(bands[key])
        hi = bands["caption_top"] - 30 - HEIGHTS[lane]   # graphics stay above captions
        fixed = max(TOP_MIN, min(v, max(TOP_MIN, hi)))
        if fixed != v:
            notes.append(f"Moved {lane} to y={fixed} to keep it in the safe area.")
        bands[key] = fixed
    bands["side"] = SIDE
    return bands, notes


def inside_safe_area(top: int, height: int) -> bool:
    """True if a block from `top` to `top + height` avoids the app's UI."""
    return top >= TOP_MIN and top + height <= CAPTION_BOTTOM_MAX
