"""Colors and fonts, from theme.json.

Every key is optional: anything missing falls back to the defaults below, so
a theme file can be as short as {"highlight": "#00E0FF"}.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "font": "fonts/Poppins-ExtraBold.ttf",
    "font_secondary": "fonts/Poppins-SemiBold.ttf",
    "caption_size": 68,
    "caption_style": "plate",       # "plate" (text on a box) or "outline"
    "caption_uppercase": False,
    "text": "#15151E",
    "plate": "#FFFFFF",
    "highlight": "#FFD84D",
    "accent": "#6B5BFF",
    "card": "#FFFFFF",
    "tag_colors": ["#FFB4C8", "#9FE8D4", "#C7B8FF", "#FFD84D", "#9ED8FF"],
    "shadow": 0.28,
}

COLOR_KEYS = ("text", "plate", "highlight", "accent", "card")
STYLES = ("plate", "outline")

# If a font file is missing, try these macOS system fonts before giving up.
SYSTEM_FALLBACKS = (
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial Bold.ttf",
)

_HEX = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


class ThemeError(ValueError):
    pass


def hex_to_rgba(value: str, alpha: int = 255) -> tuple[int, int, int, int]:
    if not isinstance(value, str) or not _HEX.match(value):
        raise ThemeError(f"not a color: {value!r} (use #RRGGBB)")
    v = value[1:]
    r, g, b = int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)
    a = int(v[6:8], 16) if len(v) == 8 else alpha
    return r, g, b, a


def resolve_font(path: str, base: Path) -> str:
    """Absolute path to a font file: relative to the theme file, then the repo,
    then a system fallback."""
    for cand in (Path(path).expanduser(), base / path, REPO / path):
        if cand.is_file():
            return str(cand.resolve())
    for f in SYSTEM_FALLBACKS:
        if Path(f).is_file():
            return f
    raise ThemeError(f"font not found: {path}")


def load(path: str | Path | None = None) -> dict:
    """Read a theme file (or just the defaults) and check every value."""
    theme = dict(DEFAULTS)
    base = REPO
    if path:
        p = Path(path).expanduser()
        if not p.is_file():
            raise ThemeError(f"theme file not found: {p}")
        try:
            user = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise ThemeError(f"{p.name} is not valid JSON: {e}") from None
        if not isinstance(user, dict):
            raise ThemeError(f"{p.name} must be a JSON object")
        unknown = set(user) - set(DEFAULTS)
        if unknown:
            raise ThemeError(f"unknown theme keys: {', '.join(sorted(unknown))}")
        theme.update(user)
        base = p.resolve().parent

    for k in COLOR_KEYS:
        hex_to_rgba(theme[k])
    if not theme["tag_colors"] or not isinstance(theme["tag_colors"], list):
        raise ThemeError("tag_colors must be a list of colors")
    for c in theme["tag_colors"]:
        hex_to_rgba(c)
    if theme["caption_style"] not in STYLES:
        raise ThemeError(f"caption_style must be one of: {', '.join(STYLES)}")
    size = theme["caption_size"]
    if not isinstance(size, (int, float)) or not 36 <= size <= 120:
        raise ThemeError("caption_size must be a number between 36 and 120")
    if not isinstance(theme["shadow"], (int, float)) or not 0 <= theme["shadow"] <= 1:
        raise ThemeError("shadow must be between 0 and 1")
    theme["font"] = resolve_font(theme["font"], base)
    theme["font_secondary"] = resolve_font(theme["font_secondary"], base)
    return theme
