"""Decide what appears on screen and when: the motion board.

Lanes:

  hook        a title card over the first beat
  captions    the cards themselves, minus any another lane owns
  emphasis    a highlighter sweep on the word that matters
  payoff      the last card, swept whole
  toolbox     a card that fills up, one row per item, when several sentences
              in a row start with the same word ("Use Notion... Use Figma...")
  checklist   an "includes" card that ticks along when the speaker lists
              things inside one sentence ("a tripod, a microphone, a softbox")
  mentions    a small tag when a tool is named
  closing     a name card at the end

Nothing is placed by hand. Every beat sits on the real timestamp of a word,
and a lane with nothing to show stays empty.
"""
from __future__ import annotations

import math

from . import lang as lang_mod
from .captions import DEFAULT_TOOLS, ends_sentence, fold, folded, strip_punct

# Kept in step with the animation lengths in render.py.
EXIT_DUR = 0.14
ENTER_LEAD = 0.06
MIN_TAG_SECONDS = 1.0


# --- toolbox -------------------------------------------------------------

def detect_enumeration(cards, *, min_items=2, max_gap=1.2):
    """Longest run of consecutive cards opening with the same word.

    Returns the card indexes, or [] if the run is shorter than `min_items`.
    """
    best: list[int] = []
    run: list[int] = []
    for i, c in enumerate(cards):
        first = c["text"].split()
        lead = fold(first[0]) if first else ""
        prev = fold(cards[i - 1]["text"].split()[0]) if run else None
        if run and lead == prev and c["start"] - cards[i - 1]["end"] < max_gap:
            run.append(i)
        else:
            run = [i]
        if len(run) > len(best):
            best = list(run)
    return best if len(best) >= min_items else []


def _item_label(card, terms_f, dull):
    """What goes on the row: the named tool, else the longest content word."""
    for w in card["words"]:
        if fold(w["text"]) in terms_f:
            return w["text"], w["start"]
    cand = [w for w in card["words"] if fold(w["text"]) not in dull and len(w["text"]) >= 6]
    if cand:
        w = max(cand, key=lambda x: len(x["text"]))
        return w["text"], w["start"]
    w = card["words"][-1]
    return w["text"], w["start"]


def enumeration_items(cards, idx, terms_f, pack, features=None):
    """Rows for a detected run, or None when the labels aren't worth a card.

    Three cards opening alike can be an accident of speech; the test is
    whether the labels are words anyone would put on a tag.
    """
    if not idx:
        return None
    dull, leads = folded(pack["dull"]), folded(pack["leads"])
    features = features or {}
    items = []
    for n, ci in enumerate(idx, start=1):
        label, at = _item_label(cards[ci], terms_f, dull)
        items.append({"n": n, "label": label, "at": at,
                      "feature": features.get(fold(label), ""), "color": n - 1})
    labels = [fold(i["label"]) for i in items]
    if len(set(labels)) < len(labels):
        return None
    if any(len(lb) < 5 or lb in dull or lb in leads for lb in labels):
        return None
    return items


# --- highlighter ------------------------------------------------------------

def pick_emphasis(cards, owned, terms_f, dull, *, min_len=10, min_gap=5.0,
                  max_per_minute=4):
    """At most one highlight per card, never two within `min_gap` seconds,
    never the same word twice. Too many and the marker stops meaning anything."""
    out, last, seen = [], -99.0, set()
    for i, c in enumerate(cards):
        if i in owned:
            continue
        chosen = next((w for w in c["words"] if fold(w["text"]) in terms_f), None)
        if chosen is None:
            cand = [w for w in c["words"]
                    if len(w["text"]) >= min_len and fold(w["text"]) not in dull]
            if cand:
                chosen = max(cand, key=lambda x: len(x["text"]))
        if not chosen:
            continue
        key = fold(chosen["text"])
        if key in seen or chosen["start"] - last < min_gap:
            continue
        out.append({"text": chosen["text"], "start": chosen["start"],
                    "end": chosen["end"], "card": i})
        seen.add(key)
        last = chosen["start"]
    if out:
        cap = max(1, math.ceil(out[-1]["start"] / 60.0 * max_per_minute))
        out = out[:cap]
    return out


# --- checklist ----------------------------------------------------------------

def _is_verbish(word, tails):
    w = fold(strip_punct(word))
    return any(w.endswith(t) for t in tails)


def detect_checklist(words, *, language="en", min_items=3, max_items=4,
                     max_span=20.0, max_frag_words=6, max_gap=6.0, hold=2.0):
    """Find a list spoken inside one sentence and turn it into rows.

    Needs the raw words: the commas are the signal, and caption cards have
    had their punctuation removed.

    Each comma-separated fragment gives its head noun, the longest word that
    isn't grammar or a verb, so "a big microphone" becomes "microphone".
    """
    pack = lang_mod.get(language)
    leads, dull, tails = folded(pack["leads"]), folded(pack["dull"]), pack["verb_tails"]
    conj = folded(pack["conjunctions"])
    runs, cur = [], []
    for w in words:
        cur.append(w)
        if ends_sentence(w["text"]):
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)

    def head_of(frag):
        # The first fragment carries the lead-in ("my kit is a tripod,"),
        # and its item sits at the end, so look at the tail only. Later ones
        # open with their item; a missing full stop can glue the next
        # sentence after it, so look at the start.
        near = frag[:max_frag_words] if items else frag[-max_frag_words:]
        heads = [x for x in near
                 if len(strip_punct(x["text"])) >= 6
                 and not _is_verbish(x["text"], tails)
                 and fold(strip_punct(x["text"])) not in leads
                 and fold(strip_punct(x["text"])) not in dull]
        return max(heads, key=lambda x: len(strip_punct(x["text"]))) if heads else None

    out = []
    for run in runs:
        items: list[dict] = []

        def _take(frag):
            head = head_of(frag)
            if head:
                items.append({"label": strip_punct(head["text"]),
                              "at": round(head["start"], 3)})

        frag = []
        for w in run:
            # Inside a list, "a softbox and a notebook" is two items.
            if (items and frag and fold(strip_punct(w["text"])) in conj
                    and not frag[-1]["text"].rstrip().endswith(",")):
                _take(frag)
                frag = []
            frag.append(w)
            if w["text"].rstrip().endswith((",", ":", ";")) or w is run[-1]:
                _take(frag)
                frag = []
        seen, uniq = set(), []
        for it in items:
            k = fold(it["label"])
            if k not in seen:
                seen.add(k)
                uniq.append(it)
        # A real list is said quickly; a long gap means the thread moved on.
        tight = uniq[:1]
        for a, b in zip(uniq, uniq[1:]):
            if b["at"] - a["at"] > max_gap:
                break
            tight.append(b)
        uniq = tight[:max_items]
        if len(uniq) < min_items or uniq[-1]["at"] - uniq[0]["at"] > max_span:
            continue
        out.append({"items": uniq,
                    "start": round(max(0.0, uniq[0]["at"] - 0.4), 3),
                    "end": round(uniq[-1]["at"] + hold, 3)})
    return out


# --- mentions -------------------------------------------------------------------

def pick_mentions(cards, terms, features=None, *, hold=2.9, repeat_after=30.0,
                  exclude=()):
    """A tag for the moment a tool is named.

    A term shows again only after it has been off screen a while, and two tags
    never share the slot: a name said right after another waits its turn
    (at most about a second) instead of overlapping it.
    """
    lookup = {fold(t): t for t in terms}
    features = features or {}
    skip = folded(exclude)
    starts = sorted(w["start"] for c in cards for w in c["words"])
    out, last_shown = [], {}
    for c in cards:
        ws = c["words"]
        for i in range(len(ws)):
            for span in (3, 2, 1):        # longest match first: "Google Drive" over "Google"
                if i + span > len(ws):
                    continue
                key = fold(strip_punct(" ".join(x["text"] for x in ws[i:i + span])))
                if key not in lookup:
                    continue
                if key in skip:
                    break
                spoken = ws[i]["start"]
                if spoken - last_shown.get(key, -1e9) < repeat_after:
                    break
                at = spoken
                if out:
                    prev = out[-1]
                    free = prev["at"] + MIN_TAG_SECONDS + 0.25
                    if at < free:
                        at = next((t for t in starts if t >= free - 1e-6), free)
                    prev["until"] = min(prev["until"], round(at - 0.25, 3))
                out.append({"label": lookup[key], "feature": features.get(key, ""),
                            "color": len(out), "at": round(at, 3),
                            "until": round(max(at + MIN_TAG_SECONDS, spoken + hold), 3)})
                last_shown[key] = spoken
                break
    return out


# --- hook and closing -------------------------------------------------------------

def hook_timing(cards):
    """(start, end) of the hook: on screen from the first frame until just
    after the first card is spoken, and never longer than 1.6 s."""
    if not cards:
        return 0.06, 1.6
    return 0.06, round(min(cards[0]["end"] + 0.16, 1.60), 3)


def closing_start(cards, duration):
    """When the closing card enters.

    The last half second by default. If the video ends on a one-word card
    ("Bye!"), the card enters in the pause before it, so it's already up when
    that word is said.
    """
    start = duration - 0.46
    last = cards[-1] if cards else None
    if last and len(last["words"]) <= 1:
        start = min(start, last["start"] - 0.30)
    return round(max(0.0, start), 3)


def _overlaps(a, b, pad=0.1):
    return a[0] - pad < b[1] and b[0] - pad < a[1]


def fit_mention(m, busy, max_wait=1.2, gap=0.12):
    """Fit a tag into the top band: wait for whatever is there to leave (up to
    `max_wait` seconds), and leave before the next thing arrives. Returns the
    adjusted tag, or None if it can't stay up for at least a second."""
    m = dict(m)
    spoken = m["at"]
    for b in sorted(busy):
        if _overlaps((m["at"], m["until"] + 0.22), b, pad=0.0) and b[0] <= m["at"]:
            m["at"] = round(b[1] + gap, 3)
    if m["at"] - spoken > max_wait:
        return None
    for b in sorted(busy):
        if b[0] > m["at"] and b[0] < m["until"] + 0.22 + gap:
            m["until"] = round(b[0] - 0.22 - gap, 3)
    if m["until"] - m["at"] < MIN_TAG_SECONDS:
        return None
    return m


def fit_after(run, busy, gap=0.15):
    """Start a checklist once the band is free. If waiting would mean missing
    its first item, the checklist is dropped (returns None)."""
    run = dict(run)
    for b in sorted(busy):
        if _overlaps((run["start"], run["end"]), b):
            run["start"] = round(b[1] + gap, 3)
    if run["start"] > run["items"][0]["at"]:
        return None
    if any(_overlaps((run["start"], run["end"]), b) for b in busy):
        return None
    return run


def build(cards, *, duration, words=None, language="en", fps=30, name="",
          handle="", hook=True, toolbox=True, checklist=True, mentions=True,
          closing=True, highlight=True, terms=DEFAULT_TOOLS, features=None,
          exclude_terms=(), hook_text=None):
    """The whole board as one dict. `words` are the raw (punctuated) words."""
    pack = lang_mod.get(language)
    terms_f = folded(terms)
    dull = folded(pack["dull"])
    features = {fold(k): v for k, v in (features or {}).items()}
    owned: set[int] = set()

    enum_idx = detect_enumeration(cards) if toolbox else []
    items = enumeration_items(cards, enum_idx, terms_f, pack, features)
    if not items:
        enum_idx = []

    # Hook: with a list, it promises the count the toolbox pays off. Without
    # one there's nothing to promise, so it borrows the opening words.
    first = cards[0] if cards else None
    if enum_idx:
        text = pack["hook_count"].format(n=len(enum_idx))
        slots = len(enum_idx)
    else:
        text = first["text"] if first else ""
        if first and len(first["words"]) < 5 and len(cards) > 1:
            nxt = cards[1]["text"]
            text = f"{text} {nxt[0].lower()}{nxt[1:]}"
        slots = 0
    if hook_text and hook_text.strip():
        text = hook_text.strip()
    h_start, h_end = hook_timing(cards)
    hook_lane = ({"text": text, "start": h_start, "end": h_end, "slots": slots}
                 if hook and text else None)

    # Closing card.
    closing_lane = None
    if closing and (name or handle):
        start = closing_start(cards, duration)
        if cards and len(cards[-1]["words"]) <= 1:
            owned.add(len(cards) - 1)
        closing_lane = {"name": name, "handle": handle, "start": start,
                        "end": round(duration, 3)}

    toolbox_lane = None
    if enum_idx:
        owned.update(enum_idx)
        toolbox_lane = {
            "title": pack["toolbox_title"],
            "boxes": len(enum_idx),
            "start": round(max(0.0, cards[enum_idx[0]]["start"] - 0.44), 3),
            "items": items,
            "end": round(cards[enum_idx[-1]]["end"] + 0.95, 3),
        }

    # Checklists and mentions share the top band with the toolbox, so each
    # waits for the slot to be free. Spans include the exit animation.
    busy = []
    if toolbox_lane:
        busy.append((toolbox_lane["start"], toolbox_lane["end"] + 0.2))
    if hook_lane:
        busy.append((hook_lane["start"], hook_lane["end"] + 0.18))
    check_lane = []
    if checklist and words:
        for run in detect_checklist(words, language=language):
            # A list right after the toolbox: the toolbox closes sooner
            # instead of the list losing its first item.
            if toolbox_lane and run["start"] > cards[enum_idx[-1]]["end"]:
                cut = max(cards[enum_idx[-1]]["end"] + 0.25, run["start"] - 0.35)
                if cut < toolbox_lane["end"]:
                    toolbox_lane["end"] = round(cut, 3)
                    busy[0] = (toolbox_lane["start"], toolbox_lane["end"] + 0.2)
            run = fit_after(run, busy)
            if run:
                run["title"] = pack["checklist_title"]
                check_lane.append(run)
                busy.append((run["start"], run["end"] + 0.24))
    if closing_lane:
        busy.append((closing_lane["start"], closing_lane["end"]))
    mention_lane = []
    if mentions:
        for m in pick_mentions(cards, terms, features, exclude=exclude_terms):
            m = fit_mention(m, busy)
            if m:
                mention_lane.append(m)
                busy.append((m["at"], m["until"] + 0.22))
        for k, m in enumerate(mention_lane):
            m["color"] = k

    emphasis = (pick_emphasis(cards, owned, terms_f, dull, min_len=pack["emphasis_min"])
                if highlight else [])

    visible = [dict(c, index=i) for i, c in enumerate(cards) if i not in owned]
    # A caption must be gone before the next one arrives, or both sit on screen.
    for a, b in zip(visible, visible[1:]):
        latest = b["start"] - (EXIT_DUR + ENTER_LEAD + 0.02)
        a["show_until"] = round(max(a["start"] + 0.2, min(a["end"] + 0.35, latest)), 3)
    if visible:
        visible[-1]["show_until"] = round(min(duration, visible[-1]["end"] + 0.35), 3)

    payoff = None
    if visible and highlight:
        tail = visible[-1]
        payoff = {"card": tail["index"], "start": tail["start"], "end": tail["end"]}
        emphasis = [e for e in emphasis if e["card"] != tail["index"]]

    return {"duration": round(duration, 3), "fps": fps, "language": pack["code"],
            "hook": hook_lane, "captions": visible, "emphasis": emphasis,
            "payoff": payoff, "toolbox": toolbox_lane, "checklists": check_lane,
            "mentions": mention_lane, "closing": closing_lane}
