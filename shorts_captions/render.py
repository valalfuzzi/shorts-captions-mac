"""Draw the motion board as transparent 1080x1920 frames, with Pillow.

Each lane becomes an element: a few sprites drawn once, plus a `state(t)`
that says where the sprite sits at time t (offset, scale, rotation, opacity).
Frames come out as raw RGBA bytes that ffmpeg lays over the video.

Two things keep this fast enough on a laptop:

* Sprites are drawn once and cached; a frame only moves and blends them.
* When nothing is moving (most of the time), the previous frame's bytes are
  reused instead of drawing it again.
"""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .safe_zones import H, W
from .theme import hex_to_rgba

MARGIN = 48          # room around a sprite for its shadow and rotation


# --- easing ---------------------------------------------------------------

def back_out(x: float, s: float = 1.70158) -> float:
    x = min(1.0, max(0.0, x)) - 1.0
    return 1.0 + (s + 1.0) * x ** 3 + s * x ** 2


def power3_in(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x ** 3


def power2_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1.0 - (1.0 - x) ** 2


def lerp(a: float, b: float, p: float) -> float:
    return a + (b - a) * p


class Pose:
    """Where a sprite sits relative to its resting place."""
    __slots__ = ("dx", "dy", "sx", "sy", "rot", "alpha")

    def __init__(self, dx=0.0, dy=0.0, sx=1.0, sy=1.0, rot=0.0, alpha=1.0):
        self.dx, self.dy, self.sx, self.sy, self.rot, self.alpha = dx, dy, sx, sy, rot, alpha

    def key(self):
        return (round(self.dx, 1), round(self.dy, 1), round(self.sx, 3),
                round(self.sy, 3), round(self.rot, 2), round(self.alpha, 3))


def enter_exit(t, t_in, t_out, *, in_dur, out_dur, from_pose, to_pose, ease_in):
    """Pose for an element that pops in at t_in and leaves at t_out.

    Returns None while it's off screen. `from_pose` is the entrance start,
    `to_pose` the exit end.
    """
    if t < t_in or (t_out is not None and t >= t_out + out_dur):
        return None
    if t < t_in + in_dur:
        p = (t - t_in) / in_dur
        e = ease_in(p)
        a = power2_out(min(1.0, p * 1.6))
        f = from_pose
        return Pose(lerp(f.dx, 0, e), lerp(f.dy, 0, e), lerp(f.sx, 1, e),
                    lerp(f.sy, 1, e), lerp(f.rot, 0, e), a)
    if t_out is not None and t >= t_out:
        p = power3_in((t - t_out) / out_dur)
        g = to_pose
        return Pose(lerp(0, g.dx, p), lerp(0, g.dy, p), lerp(1, g.sx, p),
                    lerp(1, g.sy, p), lerp(0, g.rot, p), lerp(1, g.alpha, p))
    return Pose()


# --- drawing helpers ----------------------------------------------------------

@lru_cache(maxsize=64)
def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def text_w(f, s: str) -> float:
    return f.getlength(s)


def spaced_text(draw, xy, s, f, fill, spacing):
    """Text with extra letter spacing, for small uppercase labels."""
    x, y = xy
    for ch in s:
        draw.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += text_w(f, ch) + spacing
    return x


def spaced_w(f, s, spacing):
    return sum(text_w(f, ch) for ch in s) + spacing * max(0, len(s) - 1)


def with_shadow(img: Image.Image, strength: float, blur=22, offset=(0, 14)):
    """Add a soft drop shadow under everything opaque in `img`."""
    if strength <= 0:
        return img
    alpha = img.getchannel("A")
    shadow = Image.new("RGBA", img.size, (10, 10, 25, 0))
    mask = alpha.point(lambda v: int(v * strength))
    shadow.putalpha(mask)
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.alpha_composite(shadow, offset)
    out.alpha_composite(img)
    return out


def fade(img: Image.Image, alpha: float) -> Image.Image:
    if alpha >= 0.999:
        return img
    out = img.copy()
    a = out.getchannel("A").point(lambda v: int(v * max(0.0, alpha)))
    out.putalpha(a)
    return out


def place(frame: Image.Image, sprite: Image.Image, center, pose: Pose):
    """Transform `sprite` by `pose` and composite it centered on `center`."""
    img = sprite
    if abs(pose.sx - 1) > 1e-3 or abs(pose.sy - 1) > 1e-3:
        w = max(1, int(img.width * pose.sx))
        h = max(1, int(img.height * pose.sy))
        img = img.resize((w, h), Image.BICUBIC)
    if abs(pose.rot) > 0.01:
        img = img.rotate(pose.rot, resample=Image.BICUBIC, expand=True)
    img = fade(img, pose.alpha)
    cx, cy = center
    x = int(round(cx + pose.dx - img.width / 2))
    y = int(round(cy + pose.dy - img.height / 2))
    # Crop to the frame by hand: older Pillow refuses negative positions.
    left, top = max(0, -x), max(0, -y)
    right = min(img.width, frame.width - x)
    bottom = min(img.height, frame.height - y)
    if right <= left or bottom <= top:
        return
    if (left, top, right, bottom) != (0, 0, img.width, img.height):
        img = img.crop((left, top, right, bottom))
    frame.alpha_composite(img, (x + left, y + top))


def wrap(words, f, max_w):
    """Greedy line wrap. `words` is a list of strings; returns lists of indexes."""
    lines, cur, cur_w = [], [], 0.0
    space = text_w(f, " ")
    for i, wd in enumerate(words):
        w = text_w(f, wd)
        add = w if not cur else cur_w + space + w
        if cur and add > max_w:
            lines.append(cur)
            cur, cur_w = [i], w
        else:
            cur.append(i)
            cur_w = add
    if cur:
        lines.append(cur)
    return lines


def balanced_wrap(words, f, max_w):
    """Wrap into as few lines as greedy would, but with lines of similar
    length, so a caption never leaves one word alone on its last line."""
    lines = wrap(words, f, max_w)
    if len(lines) <= 1:
        return lines
    widest = max(text_w(f, w) for w in words)
    lo, hi = widest, float(max_w)
    for _ in range(14):
        mid = (lo + hi) / 2
        if len(wrap(words, f, mid)) <= len(lines):
            hi = mid
        else:
            lo = mid
    return wrap(words, f, hi + 0.5)


def _check_mark(draw, box, color, width):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    pts = [(x0 + w * 0.22, y0 + h * 0.52), (x0 + w * 0.42, y0 + h * 0.72),
           (x0 + w * 0.78, y0 + h * 0.30)]
    draw.line(pts, fill=color, width=width, joint="curve")


# --- sprites --------------------------------------------------------------------

class Painter:
    """Draws every sprite from the theme. Sprites are cached by their inputs."""

    def __init__(self, theme: dict, bands: dict):
        self.t = theme
        self.bands = bands
        self.ink = hex_to_rgba(theme["text"])
        self.paper = hex_to_rgba(theme["plate"])
        self.card = hex_to_rgba(theme["card"])
        self.accent = hex_to_rgba(theme["accent"])
        self.hl = hex_to_rgba(theme["highlight"])
        self.tags = [hex_to_rgba(c) for c in theme["tag_colors"]]
        self.bold = theme["font"]
        self.semi = theme["font_secondary"]
        self.cache: dict = {}

    def tag_color(self, i):
        return self.tags[i % len(self.tags)]

    # captions
    def caption(self, card: dict, hl_words: tuple, p: float, whole: bool = False):
        """A caption card. `hl_words` are word indexes to highlight, swept to
        fraction `p` (0..1). `whole` sweeps every line end to end instead."""
        key = ("cap", card["index"], hl_words, round(p, 2), whole)
        if key in self.cache:
            return self.cache[key]
        th = self.t
        size = int(th["caption_size"])
        f = font(self.bold, size)
        words = [w["text"] for w in card["words"]]
        if th["caption_uppercase"]:
            words = [w.upper() for w in words]
        pad_x, pad_y = int(size * 0.36), int(size * 0.2)
        max_w = W - 2 * self.bands["side"] - 2 * pad_x
        lines = balanced_wrap(words, f, max_w)
        asc, desc = f.getmetrics()
        line_h = int(size * 1.22)
        space = text_w(f, " ")
        block_w = max(sum(text_w(f, words[i]) for i in ln) + space * (len(ln) - 1)
                      for ln in lines)
        cw = int(block_w + 2 * pad_x + 2 * MARGIN)
        ch = int(line_h * len(lines) + 2 * pad_y + 2 * MARGIN)
        img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        plate = th["caption_style"] == "plate"
        layout = []
        for li, ln in enumerate(lines):
            lw = sum(text_w(f, words[i]) for i in ln) + space * (len(ln) - 1)
            x = (cw - lw) / 2
            base = MARGIN + pad_y + li * line_h + (line_h + asc - desc) / 2
            layout.append((ln, x, base, lw))
        if plate:
            for ln, x, base, lw in layout:
                top = base - asc * 0.86 - pad_y
                bot = base + desc * 0.55 + pad_y
                d.rounded_rectangle((x - pad_x, top, x + lw + pad_x, bot),
                                    radius=int(size * 0.28), fill=self.paper)
            img = with_shadow(img, th["shadow"] * 0.8, blur=16, offset=(0, 8))
            d = ImageDraw.Draw(img)
        # highlighter, behind the text
        if whole and p > 0:
            total = sum(lw for _, _, _, lw in layout)
            left = total * p
            for ln, x, base, lw in layout:
                part = min(lw, left)
                left -= part
                if part > 0:
                    d.rounded_rectangle((x - size * 0.14, base - asc * 0.74,
                                         x + part + (size * 0.14 if part >= lw else 0),
                                         base + desc * 0.32),
                                        radius=int(size * 0.14), fill=self.hl)
            hl_words = ()
        for ln, x, base, lw in layout:
            cx = x
            for i in ln:
                ww = text_w(f, words[i])
                if i in hl_words and p > 0:
                    x0 = cx - size * 0.14
                    full = ww + size * 0.28
                    d.rounded_rectangle((x0, base - asc * 0.74, x0 + full * p,
                                         base + desc * 0.32),
                                        radius=int(size * 0.14), fill=self.hl)
                cx += ww + space
        for ln, x, base, lw in layout:
            cx = x
            for i in ln:
                if plate:
                    d.text((cx, base), words[i], font=f, fill=self.ink, anchor="ls")
                else:
                    d.text((cx, base), words[i], font=f, fill=self.paper, anchor="ls",
                           stroke_width=max(4, size // 10), stroke_fill=self.ink)
                cx += text_w(f, words[i]) + space
        if not plate:
            img = with_shadow(img, th["shadow"] * 0.6, blur=10, offset=(0, 6))
        self.cache[key] = img
        return img

    # shared card pieces
    def _card_base(self, w, h, header_h, title=None, right=None):
        img = Image.new("RGBA", (w + 2 * MARGIN, h + 2 * MARGIN), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        box = (MARGIN, MARGIN, MARGIN + w, MARGIN + h)
        d.rounded_rectangle(box, radius=30, fill=self.card)
        # header strip, rounded on top only
        d.rounded_rectangle((MARGIN, MARGIN, MARGIN + w, MARGIN + header_h + 30),
                            radius=30, fill=self.accent)
        d.rectangle((MARGIN, MARGIN + header_h, MARGIN + w, MARGIN + header_h + 30),
                    fill=self.card)
        # three dots, like a window
        for k in range(3):
            cx = MARGIN + 34 + k * 30
            cy = MARGIN + header_h / 2
            d.ellipse((cx - 9, cy - 9, cx + 9, cy + 9), fill=(255, 255, 255, 215))
        fs = font(self.semi, 26)
        base = MARGIN + header_h / 2 + 10
        if title:
            tw = spaced_w(fs, title.upper(), 3)
            spaced_text(d, (MARGIN + (w - tw) / 2, base), title.upper(), fs,
                        (255, 255, 255, 255), 3)
        if right:
            fr = font(self.bold, 28)
            d.text((MARGIN + w - 30, base), right, font=fr, fill=(255, 255, 255, 255),
                   anchor="rs")
        return img, d

    # hook
    def hook(self, text: str, slots: int, shown: int):
        key = ("hook", text, slots, shown)
        if key in self.cache:
            return self.cache[key]
        w = 880
        f = font(self.bold, 62)
        words = text.split()
        lines = balanced_wrap(words, f, w - 2 * 52)
        line_h = 74
        header = 58
        slot_h = 70 if slots else 0
        h = header + 40 + line_h * len(lines) + slot_h + 40
        img, d = self._card_base(w, h, header)
        y = MARGIN + header + 40
        asc, _ = f.getmetrics()
        for ln in lines:
            s = " ".join(words[i] for i in ln)
            d.text((MARGIN + w / 2, y + asc * 0.95), s, font=f, fill=self.ink, anchor="ms")
            y += line_h
        if slots:
            size, gap = 46, 22
            total = slots * size + (slots - 1) * gap
            x = MARGIN + (w - total) / 2
            y += 18
            for n in range(slots):
                if n < shown:
                    d.rounded_rectangle((x, y, x + size, y + size), radius=11,
                                        outline=self.accent, width=5)
                x += size + gap
        img = with_shadow(img, self.t["shadow"])
        self.cache[key] = img
        return img

    # toolbox
    TB_HEADER, TB_ROW, TB_GAP, TB_PAD, INSET = 58, 72, 12, 24, 30

    def toolbox_width(self, items, title):
        rows = max(self.toolbox_row(it).width - 2 * MARGIN for it in items)
        head = spaced_w(font(self.semi, 26), title.upper(), 3) + 260
        return int(min(W - 2 * self.bands["side"], max(560, rows + 2 * self.INSET, head)))

    def toolbox_height(self, n):
        return self.TB_HEADER + 2 * self.TB_PAD + n * self.TB_ROW + (n - 1) * self.TB_GAP

    def toolbox_card(self, title, count, total, w):
        key = ("tb", title, count, total, w)
        if key in self.cache:
            return self.cache[key]
        h = self.toolbox_height(total)
        img, d = self._card_base(w, h, self.TB_HEADER, title=title,
                                 right=f"{count}/{total}" if count else None)
        img = with_shadow(img, self.t["shadow"])
        self.cache[key] = img
        return img

    def toolbox_row(self, item):
        key = ("tbrow", item["n"], item["label"], item["feature"], item["color"])
        if key in self.cache:
            return self.cache[key]
        fl = font(self.bold, 44)
        ff = font(self.semi, 32)
        fn = font(self.bold, 28)
        label_w = text_w(fl, item["label"])
        pill_w = label_w + 52
        num = 50
        feat_w = text_w(ff, item["feature"]) if item["feature"] else 0
        w = int(num + 20 + pill_w + (24 + feat_w if feat_w else 0))
        h = self.TB_ROW
        img = Image.new("RGBA", (w + 2 * MARGIN, h + 2 * MARGIN), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        x, cy = MARGIN, MARGIN + h / 2
        d.ellipse((x, cy - num / 2, x + num, cy + num / 2), outline=self.accent, width=4)
        d.text((x + num / 2, cy + 10), str(item["n"]), font=fn, fill=self.accent, anchor="ms")
        x += num + 20
        d.rounded_rectangle((x, cy - 30, x + pill_w, cy + 30), radius=20,
                            fill=self.tag_color(item["color"]))
        d.text((x + pill_w / 2, cy + 15), item["label"], font=fl, fill=self.ink, anchor="ms")
        if feat_w:
            d.text((x + pill_w + 24, cy + 11), item["feature"], font=ff, fill=self.ink,
                   anchor="ls")
        self.cache[key] = img
        return img

    # checklist
    CK_HEADER, CK_ROW, CK_GAP, CK_PAD = 58, 64, 8, 22

    def checklist_width(self, labels, title):
        rows = max(self.checklist_row(lb, 1.0).width - 2 * MARGIN for lb in labels)
        head = spaced_w(font(self.semi, 26), title.upper(), 3) + 260
        return int(min(W - 2 * self.bands["side"], max(520, rows + 2 * self.INSET + 20, head)))

    def checklist_height(self, n):
        return self.CK_HEADER + 2 * self.CK_PAD + n * self.CK_ROW + (n - 1) * self.CK_GAP

    def checklist_card(self, title, total, w):
        key = ("ck", title, total, w)
        if key in self.cache:
            return self.cache[key]
        h = self.checklist_height(total)
        img, _ = self._card_base(w, h, self.CK_HEADER, title=title)
        img = with_shadow(img, self.t["shadow"])
        self.cache[key] = img
        return img

    def checklist_row(self, label, fill):
        key = ("ckrow", label, round(fill, 2))
        if key in self.cache:
            return self.cache[key]
        f = font(self.bold, 48)
        box = 44
        w = int(box + 24 + text_w(f, label))
        h = self.CK_ROW
        img = Image.new("RGBA", (w + 2 * MARGIN, h + 2 * MARGIN), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        x, cy = MARGIN, MARGIN + h / 2
        bx = (x, cy - box / 2, x + box, cy + box / 2)
        if fill > 0:
            d.rounded_rectangle((bx[0], bx[1], bx[0] + box * fill, bx[3]), radius=12,
                                fill=self.accent)
        d.rounded_rectangle(bx, radius=12, outline=self.accent if fill >= 1 else self.ink,
                            width=5)
        if fill >= 1:
            _check_mark(d, bx, (255, 255, 255, 255), 6)
        d.text((x + box + 24, cy + 16), label, font=f, fill=self.ink, anchor="ls")
        self.cache[key] = img
        return img

    # mention tag
    def mention(self, m):
        key = ("mn", m["label"], m["feature"], m["color"])
        if key in self.cache:
            return self.cache[key]
        fl = font(self.bold, 62)
        ff = font(self.semi, 36)
        lw = text_w(fl, m["label"])
        pill_w, pill_h = lw + 72, 96
        fw = text_w(ff, m["feature"]) if m["feature"] else 0
        w = int(max(pill_w, fw + 44))
        h = pill_h + (70 if fw else 0)
        img = Image.new("RGBA", (w + 2 * MARGIN, h + 2 * MARGIN), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        x0 = MARGIN + (w - pill_w) / 2
        d.rounded_rectangle((x0, MARGIN, x0 + pill_w, MARGIN + pill_h), radius=26,
                            fill=self.tag_color(m["color"]))
        d.text((MARGIN + w / 2, MARGIN + pill_h / 2 + 22), m["label"], font=fl,
               fill=self.ink, anchor="ms")
        if fw:
            y = MARGIN + pill_h + 16
            fx0 = MARGIN + (w - fw - 44) / 2
            d.rounded_rectangle((fx0, y, fx0 + fw + 44, y + 54), radius=16, fill=self.paper)
            d.text((MARGIN + w / 2, y + 39), m["feature"], font=ff, fill=self.ink, anchor="ms")
        img = with_shadow(img, self.t["shadow"])
        self.cache[key] = img
        return img

    # closing card
    def closing(self, name, handle):
        key = ("close", name, handle)
        if key in self.cache:
            return self.cache[key]
        fn = font(self.bold, 60)
        fh = font(self.semi, 40)
        nw = text_w(fn, name.upper()) if name else 0
        hw = text_w(fh, handle) if handle else 0
        pill_w, pill_h = nw + 90, 110
        w = int(max(pill_w if name else 0, hw + 50))
        h = (pill_h if name else 0) + (76 if handle else 0)
        img = Image.new("RGBA", (w + 2 * MARGIN, h + 2 * MARGIN), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        y = MARGIN
        if name:
            x0 = MARGIN + (w - pill_w) / 2
            d.rounded_rectangle((x0, y, x0 + pill_w, y + pill_h), radius=32, fill=self.accent)
            d.text((MARGIN + w / 2, y + pill_h / 2 + 21), name.upper(), font=fn,
                   fill=(255, 255, 255, 255), anchor="ms")
            y += pill_h + 18
        if handle:
            hx0 = MARGIN + (w - hw - 50) / 2
            d.rounded_rectangle((hx0, y, hx0 + hw + 50, y + 58), radius=18, fill=self.paper)
            d.text((MARGIN + w / 2, y + 43), handle, font=fh, fill=self.ink, anchor="ms")
        img = with_shadow(img, self.t["shadow"])
        self.cache[key] = img
        return img


# --- elements -------------------------------------------------------------------

def _knock(t, beats, amp=7.0, dur=0.1):
    """A small sideways bump right after each beat, like something dropped in."""
    for b in beats:
        if b <= t < b + dur:
            return amp * math.sin(math.pi * (t - b) / dur)
    return 0.0


class Overlay:
    """Turns a board into frames."""

    def __init__(self, board: dict, theme: dict, bands: dict):
        self.b = board
        self.p = Painter(theme, bands)
        self.bands = bands
        self.fps = board["fps"]
        self.duration = board["duration"]
        self.emph = {e["card"]: e for e in board.get("emphasis") or []}
        self.payoff = board.get("payoff")

    def n_frames(self):
        return int(math.ceil(self.duration * self.fps))

    # each lane returns a list of (sprite, center, pose) to draw at time t
    def _captions(self, t):
        out = []
        top = self.bands["caption_top"]
        for c in self.b["captions"]:
            pose = enter_exit(t, max(0.0, c["start"] - 0.06), c["show_until"],
                              in_dur=0.18, out_dur=0.14,
                              from_pose=Pose(dy=46, rot=1.2),
                              to_pose=Pose(dy=-34, rot=-1, alpha=0),
                              ease_in=lambda x: back_out(x, 2.4))
            if pose is None:
                continue
            hl, p = (), 0.0
            e = self.emph.get(c["index"])
            if e:
                idx = next((k for k, w in enumerate(c["words"]) if w["start"] == e["start"]), None)
                if idx is not None:
                    hl, p = (idx,), power2_out((t - e["start"] - 0.06) / 0.2)
            whole = bool(self.payoff and self.payoff["card"] == c["index"])
            if whole:
                hl = ()
                p = power2_out((t - self.payoff["start"] - 0.1) / 0.5)
            p = max(0.0, min(1.0, p))
            spr = self.p.caption(c, hl, p, whole)
            center = (W / 2, top - MARGIN + spr.height / 2)
            out.append((spr, center, pose))
        return out

    def _hook(self, t):
        h = self.b.get("hook")
        if not h:
            return []
        pose = enter_exit(t, h["start"], h["end"], in_dur=0.26, out_dur=0.18,
                          from_pose=Pose(dy=54, sx=0.88, sy=0.88, rot=-1.5),
                          to_pose=Pose(dy=-60, rot=-2, alpha=0),
                          ease_in=lambda x: back_out(x, 3))
        if pose is None:
            return []
        shown = sum(1 for n in range(h["slots"]) if t >= h["start"] + 0.28 + n * 0.08)
        spr = self.p.hook(h["text"], h["slots"], shown)
        center = (W / 2, self.bands["hook_top"] - MARGIN + spr.height / 2)
        return [(spr, center, pose)]

    def _row_x(self, card_w, row):
        """Center x of a row sprite, left-aligned inside a card of width card_w."""
        return W / 2 - card_w / 2 + self.p.INSET + row.width / 2 - MARGIN

    def _toolbox(self, t):
        tb = self.b.get("toolbox")
        if not tb or t < tb["start"] or t >= tb["end"] + 0.2:
            return []
        items, total = tb["items"], tb["boxes"]
        top = self.bands["top_top"]
        cw = self.p.toolbox_width(items, tb["title"])
        if t >= tb["end"]:
            # Closing: the window folds up from its top edge, rows and all.
            p = power3_in((t - tb["end"]) / 0.2)
            full = self._toolbox_full(tb, cw)
            sy, sx = lerp(1, 0.02, p), lerp(1, 0.86, p)
            dy = -full.height * (1 - sy) / 2
            return [(full, (W / 2, top - MARGIN + full.height / 2),
                     Pose(dy=dy, sx=sx, sy=sy, alpha=lerp(1, 0, p)))]
        count = sum(1 for it in items if t >= it["at"] + 0.06)
        card = self.p.toolbox_card(tb["title"], count, total, cw)
        center = (W / 2, top - MARGIN + card.height / 2)
        pose = enter_exit(t, tb["start"], None, in_dur=0.3, out_dur=0.2,
                          from_pose=Pose(dy=40, sx=0.9, sy=0.9, rot=-1.5), to_pose=Pose(),
                          ease_in=lambda x: back_out(x, 3))
        knock = _knock(t, [it["at"] + 0.16 for it in items])
        pose.dx += knock
        out = [(card, center, pose)]
        tilts = [-1.6, 1.4, -1.2, 1.8]
        for k, it in enumerate(items):
            rp = enter_exit(t, it["at"], None, in_dur=0.34, out_dur=0.1,
                            from_pose=Pose(dy=52, sx=0.9, sy=0.9, rot=tilts[k % 4] * 3),
                            to_pose=Pose(), ease_in=lambda x: back_out(x, 2.6))
            if rp is None:
                continue
            rp.dx += knock
            row = self.p.toolbox_row(it)
            ry = top + self.p.TB_HEADER + self.p.TB_PAD + k * (self.p.TB_ROW + self.p.TB_GAP) \
                + self.p.TB_ROW / 2
            out.append((row, (self._row_x(cw, row), ry), rp))
        return out

    def _toolbox_full(self, tb, cw):
        key = ("tbfull", tb["title"], tb["boxes"], cw)
        cache = self.p.cache
        if key not in cache:
            card = self.p.toolbox_card(tb["title"], tb["boxes"], tb["boxes"], cw).copy()
            for k, it in enumerate(tb["items"]):
                row = self.p.toolbox_row(it)
                y = self.p.TB_HEADER + self.p.TB_PAD + k * (self.p.TB_ROW + self.p.TB_GAP)
                card.alpha_composite(row, (self.p.INSET, y))
            cache[key] = card
        return cache[key]

    def _checklists(self, t):
        out = []
        top = self.bands["top_top"]
        for run in self.b.get("checklists") or []:
            if t < run["start"] or t >= run["end"] + 0.24:
                continue
            labels = [it["label"] for it in run["items"]]
            cw = self.p.checklist_width(labels, run["title"])
            if t >= run["end"]:
                full = self._checklist_full(run, cw)
                p = power3_in((t - run["end"]) / 0.24)
                out.append((full, (W / 2, top - MARGIN + full.height / 2),
                            Pose(dy=lerp(0, -70, p), rot=lerp(0, -2, p), alpha=1 - p)))
                continue
            card = self.p.checklist_card(run["title"], len(labels), cw)
            center = (W / 2, top - MARGIN + card.height / 2)
            pose = enter_exit(t, run["start"], None, in_dur=0.28, out_dur=0.24,
                              from_pose=Pose(dy=34, sx=0.92, sy=0.92, rot=-1.2),
                              to_pose=Pose(), ease_in=lambda x: back_out(x, 2.8))
            knock = _knock(t, [it["at"] + 0.2 for it in run["items"]], amp=5)
            pose.dx += knock
            out.append((card, center, pose))
            for k, it in enumerate(run["items"]):
                rp = enter_exit(t, it["at"], None, in_dur=0.22, out_dur=0.1,
                                from_pose=Pose(dx=-26), to_pose=Pose(),
                                ease_in=lambda x: back_out(x, 2.4))
                if rp is None:
                    continue
                rp.dx += knock
                fill = power2_out((t - it["at"] - 0.14) / 0.16)
                row = self.p.checklist_row(it["label"], max(0.0, min(1.0, fill)))
                ry = top + self.p.CK_HEADER + self.p.CK_PAD + k * (self.p.CK_ROW + self.p.CK_GAP) \
                    + self.p.CK_ROW / 2
                out.append((row, (self._row_x(cw, row), ry), rp))
        return out

    def _checklist_full(self, run, cw):
        key = ("ckfull", run["title"], tuple(i["label"] for i in run["items"]), cw)
        cache = self.p.cache
        if key not in cache:
            card = self.p.checklist_card(run["title"], len(run["items"]), cw).copy()
            for k, it in enumerate(run["items"]):
                row = self.p.checklist_row(it["label"], 1.0)
                y = self.p.CK_HEADER + self.p.CK_PAD + k * (self.p.CK_ROW + self.p.CK_GAP)
                card.alpha_composite(row, (self.p.INSET, y))
            cache[key] = card
        return cache[key]

    def _mentions(self, t):
        out = []
        top = self.bands["top_top"]
        tilts = [-2.2, 1.8, -1.6, 2.4]
        for i, m in enumerate(self.b.get("mentions") or []):
            tilt = tilts[i % 4]
            pose = enter_exit(t, m["at"], m["until"], in_dur=0.3, out_dur=0.22,
                              from_pose=Pose(dy=46, sx=0.9, sy=0.9, rot=tilt * 1.5),
                              to_pose=Pose(dy=-54, rot=-4, alpha=0),
                              ease_in=lambda x: back_out(x, 2.6))
            if pose is None:
                continue
            pose.rot += tilt
            spr = self.p.mention(m)
            out.append((spr, (W / 2, top + 40 - MARGIN + spr.height / 2), pose))
        return out

    def _closing(self, t):
        c = self.b.get("closing")
        if not c:
            return []
        pose = enter_exit(t, c["start"], None, in_dur=0.18, out_dur=0.1,
                          from_pose=Pose(sx=1.1, sy=1.1, rot=2.5), to_pose=Pose(),
                          ease_in=lambda x: back_out(x, 2.8))
        if pose is None:
            return []
        spr = self.p.closing(c["name"], c["handle"])
        return [(spr, (W / 2, self.bands["closing_top"] - MARGIN + spr.height / 2), pose)]

    def draws(self, t):
        return (self._hook(t) + self._toolbox(t) + self._checklists(t)
                + self._mentions(t) + self._closing(t) + self._captions(t))

    def frame(self, t) -> Image.Image:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for spr, center, pose in self.draws(t):
            place(img, spr, center, pose)
        return img

    def frames(self):
        """Yield raw RGBA bytes for every frame, reusing unchanged ones."""
        last_key, last_bytes = None, None
        for n in range(self.n_frames()):
            t = n / self.fps
            draws = self.draws(t)
            key = tuple((id(s), round(c[0], 1), round(c[1], 1), p.key()) for s, c, p in draws)
            if key != last_key:
                img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                for spr, center, pose in draws:
                    place(img, spr, center, pose)
                last_bytes = img.tobytes()
                last_key = key
            yield last_bytes
